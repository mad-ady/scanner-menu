#!/usr/bin/python3
import yaml
import subprocess
import odroid_wiringpi as wpi
import sys
import threading
import time
import logging
from logging.config import dictConfig
import os
from datetime import datetime
from pathlib import Path

#logging config
logging_config = dict(
    version = 1,
    formatters = {
        'f': {'format':
              '%(asctime)s %(levelname)-8s (%(threadName)-15s) [%(funcName)s:%(lineno)d] %(message)s'}
    },
    handlers = {
        'c': {'class': 'logging.StreamHandler',
              'formatter': 'f',
              'level': logging.DEBUG,
              'stream': "ext://sys.stdout" },
        'f': {
              'class': 'logging.handlers.RotatingFileHandler',
              'formatter': 'f',
              'filename': '/var/log/scanner-menu.log',
              'maxBytes': 1000000,
              'backupCount': 4
        }
    },
    root = {
        'handlers': ['c'],
        'level': logging.DEBUG,
    },
)

dictConfig(logging_config)
logger = logging.getLogger(__name__)

#defaults are read from the config file
config=None
button_down=None
button_select=None
fmt=None
concatenation=None
lcd = None
output_directory = None
DEBOUNCE_TIME = None #in seconds
SAMPLE_FREQUENCY = None #in hertz
MAXIMUM = None
OUTDIR = None
master_pdf = None
cylon_thread = None
stop_cylon_thread_flag = False

btninput = {}
integrator = {}
btnoutput = {}
lastinput = {}

def readValue(button):
        #on Odroid-C1 the button value is 1 when not pressed and 0 when pressed.
        # use reverse logic
        return 1 - wpi.digitalRead(button)

def debounce(button):
    #integrator debounce inspired by Kenneth A. Kuhn -- https://hackaday.com/2010/11/09/debounce-code-one-post-to-rule-them-all/

    global integrator, btnoutput
    # Step 1: Update the integrator based on the input signal.  Note that the
    # integrator follows the input, decreasing or increasing towards the limits as
    # determined by the input state (0 or 1).

    if btninput[button] == 0:
        if integrator[button] > 0:
            integrator[button] -= 1
    elif integrator[button] < MAXIMUM:
        integrator[button] += 1

    # Step 2: Update the output state based on the integrator.  Note that the
    # output will only change states if the integrator has reached a limit, either
    # 0 or MAXIMUM.

    if integrator[button] == 0:
        #print(f"DBG: integrator - set btnoutput[{button}] = 0")
        btnoutput[button] = 0
    elif integrator[button] >= MAXIMUM:
        #print(f"DBG: integrator - set btonoutput[{button}] = 1")
        btnoutput[button] = 1
        integrator[button] = MAXIMUM

def display(string):
    # use an external program to display to LCD
    logger.info(string)
    lines = string.splitlines()
    if len(lines) < 2:
        status=get_status()
        string = string + "\n" + f"v{status:^14}>"
    subprocess.run(config['lcd'], input=string, text=True, shell=True)

def scan_document():
    """ main function where the scanning logic is implemented """

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    jpg_path = f"{OUTDIR}/scan-{timestamp}.jpg"
    pdf_path = f"{OUTDIR}/scan-{timestamp}.pdf"

    display(f"Scan {config['orientation']}\n{timestamp}")
    start_cylon_thread()

    # --- Ensure mounts ---
    mount_output = subprocess.run(["mount"], capture_output=True, text=True).stdout
    mount_count = sum("/bionic" in line for line in mount_output.splitlines())
    if mount_count != 3:
       logger.info("Mounting dev, proc, sys in /bionic")
       for fs in ("dev", "proc", "sys"):
           subprocess.run(["mount", "-o", "bind", f"/{fs}", f"/bionic/{fs}"])
    
    rotation="0 degrees"
    if config['orientation'] == "landscape":
        rotation = "90 degrees"

    # --- Run scan ---
    # Because my scanner has ancient drivers for arm, I have it configured under a chroot running Ubuntu 18.06
    logger.info(f"Running /usr/sbin/chroot /bionic /usr/bin/scanimage --format jpeg --mode Color --resolution {config['dpi']} --rotate '{rotation}' > '{jpg_path}'")

    start_time = datetime.now()
    with open(jpg_path, "wb") as out:
       
       result = subprocess.run([
          "/usr/sbin/chroot", "/bionic", "/usr/bin/scanimage",
          "--format", "jpeg",
          "--mode", "Color",
          "--resolution", str(config['dpi']),
          "--rotate", str(rotation)
       ], stdout=out, stderr=subprocess.PIPE)

       if result.stderr:
           logger.error(str(result.stderr))

    scan_time = (datetime.now() - start_time).total_seconds()
    logger.info(f"Scanning took {scan_time:.1f} seconds")

    # --- Check result ---
    if os.path.exists(jpg_path):
        size = os.path.getsize(jpg_path)
        os.chmod(jpg_path, 0o666)
        logger.info(f"Scanned {size} bytes")
        display(f"Scanned\n{size} bytes")

        if size == 0:
            logger.error("Error while scanning - size 0...")
            logger.info("Resetting the USB bus...")
            subprocess.run(["/usr/sbin/uhubctl", "-a", "cycle", "-l", "2"])
            display("Scanner reset\nPlease retry")
            time.sleep(1)
            stop_cylon_thread()
            return
            

        if config['fmt'] == "both":
            # --- Convert to PDF  ---
            logger.info("Converting to pdf...")
            subprocess.run(["convert", str(jpg_path), str(pdf_path)])

            # only for pdf do concatenation
            if config['concatenation']:

                 # append this pdf page to the master pdf
                 if os.path.exists(f"{OUTDIR}/{master_pdf}"):
                    # append
                    logger.info(f"Appending {pdf_path} to {OUTDIR}/{master_pdf}")
                    subprocess.run(["pdfunite", f"{OUTDIR}/{master_pdf}", str(pdf_path), f"{OUTDIR}/{master_pdf}.tmp"])
                    os.replace(f"{OUTDIR}/{master_pdf}.tmp", f"{OUTDIR}/{master_pdf}")
                 else:
                    # this is the first page. Rename the file
                    if os.path.exists(pdf_path):
                         logger.info(f"First page. Renamed {pdf_path} to {OUTDIR}/{master_pdf}")
                         os.replace(pdf_path, f"{OUTDIR}/{master_pdf}")
                    else:
                         logger.error("Source file or destination directory missing! Aborted concatenation")

    else:
        logger.error("Error while scanning...")
        logger.info("Resetting the USB bus...")
        subprocess.run(["/usr/sbin/uhubctl", "-a", "cycle", "-l", "2"])
        display("Scanner reset\nPlease retry")
        time.sleep(1)

    stop_cylon_thread()

def set_orientation_portrait():
    config['orientation'] = "portrait"
    display("Orientation set to Portrait.")

def set_orientation_landscape():
    config['orientation'] = "landscape"
    display("Orientation set to Landscape.")

def set_dpi_150():
    config['dpi'] = 150
    display("DPI set to 150.")

def set_dpi_300():
    config['dpi']=300
    display("DPI set to 300.")

def set_dpi_600():
    config['dpi']=600
    display("DPI set to 600.")

def set_format_both():
    config['fmt']="both"
    display("BOTH (JPG + PDF).")

def set_format_jpg():
    config['fmt']="jpg"
    display("JPG only.")

def start_concatenation():
    global master_pdf
    config['concatenation']=True
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    master_pdf = f"scan-{timestamp}-pages.pdf" 

    display("OK, started.")

def stop_concatenation():
    global master_pdf
    config['concatenation']=False
    master_pdf=None
    display("OK, stopped.")

def populate_output_subdirs():
    parent = config['output_directory']
    dirlist = []
    # Safety check
    if not os.path.isdir(parent):
        logger.warning(f"Output directory '{parent}' does not exist or is not a directory.")
        return

    # Iterate over subdirectories only
    dirlist.append({ 'label': '.', 'function': 'select_outdir', 'arguments': ['.'] })

    for entry in sorted(os.listdir(parent)):
        full_path = os.path.join(parent, entry)
        if os.path.isdir(full_path):

            dirlist.append({
                'label': entry,
                'function': 'select_outdir',
                'arguments': [full_path]
            })
    
    dirlist.append({ 'label': 'Go back', 'function': 'go_back' })
    # start navigation from here
    navigate(dirlist, ACTIONS) 

def select_outdir(dirname):
    global OUTDIR
    OUTDIR=dirname[0]
    logger.info(f"Set OUTDIR to {OUTDIR}")

def get_status():
    #logger.debug(f"concatenation={concatenation}")
    return f"{'PRT' if config['orientation']=='portrait' else 'LND'}|{config['fmt']}|{'+' if config['concatenation']==True else '1'}"

def navigate(menu_items, actions, parent=None):
    index = 0
    #display the first item without waiting for button presses
    item = menu_items[index]
    display(f"{item['label']}")

    while True:
        btninput[config['button_down']] = readValue(config['button_down'])
        btninput[config['button_select']] = readValue(config['button_select'])
        debounce(config['button_down'])
        debounce(config['button_select'])

        choice = ""

        if btnoutput[config['button_down']] == 0 and btnoutput[config['button_down']] != lastinput[config['button_down']]:
            logger.info("Button DOWN has been released")
            blink()
            choice = "n" #next

        if btnoutput[config['button_select']] == 0 and btnoutput[config['button_select']] != lastinput[config['button_select']]:
            logger.info("Button SELECT has been released")
            blink()
            choice = "s" #select
        
        # remember button state
        lastinput[config['button_down']] = btnoutput[config['button_down']]
        lastinput[config['button_select']] = btnoutput[config['button_select']]
        time.sleep(float(1/SAMPLE_FREQUENCY))

        if choice == "":
          #print("Idle loop")
          continue

        if choice == "n":
            #navigate modulo menu_items
            index = (index + 1) % len(menu_items)

        elif choice == "s":
            # Submenu
            if "children" in item:
                navigate(item["children"], actions, parent=menu_items)
                # once the submenu finishes, return to the first selection in the menu
                index = 0
            # Function
            elif "function" in item:
                func_name = item["function"]
                logger.debug(f"func_name={func_name}")
                func = actions.get(func_name)
                arguments = None
                if "arguments" in item:
                    arguments = item["arguments"]
                logger.debug(f"func={func}, args={arguments}")
                if func:
                    # if function name implies "back", break out
                    if func_name == "go_back":
                        logger.debug("Have to go back to first item in the menu")
                        # break execution in this submenu and return to the first item in the parent submenu
                        return
                    else:
                        # run the specific function
                        if arguments == None:
                            func()
                        else:
                            func(arguments)
                    
                else:
                    display(f" No action defined for '{func_name}'.")
            elif "program" in item:
                logger.info(f"Running program {item['program']}")
                subprocess.run(item["program"], text=True, shell=True)
            else:
                display(f"No function or program assigned to {item}.")

        item = menu_items[index]
        display(f"{item['label']}")

def leds_on():
    """Turn all LEDs on."""
    for pin in config['leds']:
        wpi.digitalWrite(pin, 1)

def leds_off():
    """Turn all LEDs off."""
    for pin in config['leds']:
        wpi.digitalWrite(pin, 0)

def blink(delay=0.3):
    """Blink all LEDs once."""
    leds_on()
    time.sleep(delay)
    leds_off()

def cylon(delay=0.05, tail=2):
    """
    Create a Cylon/KITT-style moving light effect.
    - delay: time between LED updates
    - tail: number of LEDs lit at once (1 or 2 recommended)
    """
    global stop_cylon_thread_flag
    leds = config['leds']
    length = len(leds)

    while not stop_cylon_thread_flag:
       # Forward sweep
       for i in range(length + tail - 1):
          leds_off()
          for j in range(tail):
            idx = i - j
            if 0 <= idx < length:
                wpi.digitalWrite(leds[idx], 1)
          time.sleep(delay)

       # Reverse sweep
       for i in range(length + tail - 1, -1, -1):
          leds_off()
          for j in range(tail):
            idx = i - j
            if 0 <= idx < length:
                wpi.digitalWrite(leds[idx], 1)
          time.sleep(delay)

    # turn off the leds before exiting and reset the flag
    leds_off()
    stop_cylon_thread_flag = False

def start_cylon_thread(delay=0.07, tail=2):
    """Start a background thread running the Cylon effect."""
    global cylon_thread, stop_cylon_thread_flag

    # If already running, do nothing
    if cylon_thread and cylon_thread.is_alive():
        logger.warning("Cylon animation is already running.")
        return

    stop_cylon_thread_flag = False
    cylon_thread = threading.Thread(
        target=cylon,
        args=(delay, tail),
        daemon=True
    )
    cylon_thread.start()
    logger.debug("Cylon animation started.")

def stop_cylon_thread():
    """Stop the Cylon animation thread if running and turn off LEDs."""
    global cylon_thread, stop_cylon_thread_flag

    if cylon_thread and cylon_thread.is_alive():
        logger.info("Stopping Cylon animation...")
        stop_cylon_thread_flag = True
        cylon_thread.join()
        logger.info("Cylon animation stopped.")
    leds_off()

# mapping for the functions called by the configuration
ACTIONS = {
    "scan_document": scan_document,
    "set_orientation_portrait": set_orientation_portrait,
    "set_orientation_landscape": set_orientation_landscape,
    "set_format_both": set_format_both,
    "set_format_jpg": set_format_jpg,
    "set_dpi_150": set_dpi_150,
    "set_dpi_300": set_dpi_300,
    "set_dpi_600": set_dpi_600,
    "start_concat": start_concatenation,
    "stop_concat": stop_concatenation,
    "populate_output_subdirs": populate_output_subdirs,
    "select_outdir": select_outdir,
    "go_back": True
}

def main():
    if len(sys.argv) < 2:
        print("Error: Missing config file argument.\nUsage: python3 scanner-menu.py <config.yaml>")
        sys.exit(1)

    config_path = sys.argv[1]

    # Check if file exists and is readable
    if not os.path.isfile(config_path) or not os.access(config_path, os.R_OK):
        print(f"Error: Cannot read config file '{config_path}'.")
        sys.exit(2)

    global config, DEBOUNCE_TIME, SAMPLE_FREQUENCY, MAXIMUM, OUTDIR
    with open(config_path) as f:
        config = yaml.safe_load(f)

    wpi.wiringPiSetup()

    menu_items = config["menu"]
    
    DEBOUNCE_TIME = config["button_debounce_time"]
    SAMPLE_FREQUENCY = config["button_sample_frequency"]
    MAXIMUM = (DEBOUNCE_TIME * SAMPLE_FREQUENCY)

    OUTDIR = config["output_directory"]
   
    wpi.pinMode(config['button_down'], 0)
    wpi.pinMode(config['button_select'], 0)

    logger.debug("Setup buttons as input")
    
    # initialize integrator storage for the two buttons
    btninput[config['button_down']] = 0
    btninput[config['button_select']] = 0

    integrator[config['button_down']] = 0
    integrator[config['button_select']] = 0

    btnoutput[config['button_down']] = 0
    btnoutput[config['button_select']] = 0

    lastinput[config['button_down']] = 0
    lastinput[config['button_select']] = 0

    # initialize LEDs
    for pin in config['leds']:
        wpi.pinMode(pin, 1)  # 1 = OUTPUT
    leds_off()

    navigate(menu_items, ACTIONS)

if __name__ == "__main__":
    main()
