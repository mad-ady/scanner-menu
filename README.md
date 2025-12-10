# scanner-menu
Menu on a 16x2 LCD display to drive a scanner (running on an Odroid C1)

# Intro
This is some demo code that uses the (now-obsolete) Hardkernel LCD 16x2 board (https://www.hardkernel.com/shop/16x2-lcd-io-shield/) together with an Odroid C1+ (https://www.hardkernel.com/shop/odroid-c1-2/) - though other C-series Odroid boards can be easily adapted to work, to implement a menu system for driving an Epson (Perfection V19) desktop scanner.

The 16x2 board has a 16x2 LCD display, only 2 buttons, and a bunch of LEDs.

The LCD display implementation uses the demo C code supplied by HardKernel (due to my lazyness to implement it in python), but the menu engine runs in python. 

Here is a video demonstration of its capabilities: https://www.youtube.com/watch?v=KPr8AM-YULI

The scanner uses older armhf drivers released by Epson for RPI, that barely work on Ubuntu 18.06. So, in my case, the Odroid C1 runs Ubuntu 22.04 (dist-upgraded from the last Ubuntu 20.04 released for it), and runs Ubuntu 18.06 inside a chroot. Scanning is done by running scanimage with various parameters from inside the chroot. Output goes to a network share (mounted via NFS).

The menu offers the option to:
- Scan -> runs scanimage, checks to see if the image was not truncated, optionally converts it to PDF and appends it to a larger document.
- Set orientation -> enters a submenu to select portrait/landscape.
- Set concatenation -> enters a submenu to enable/disable concatenation. If enabled, subsequent scans are appended to the same PDF document.
- Output subdir -> optionally save the data in a different subdirectory (needs to exist, but it's dynamically found)
- Format -> select between JPG or JPG+PDF
- Set DPI -> select the scan resolution (150/300/600)
- Reset USB/Reboot/Power off

# Prerequisites
- scanimage
- HardKernel's wiringPi (both for C and Python) - 
- (optional) uhubctl - in case you need to (automatically) reset the USB port(s) in case scanning fails
- convert from imagemagik - to create PDF files
- pdfunite - to concatenate multiple pages into one PDF

# Installation
```
cd lcd16x2
make
sudo make install
cd ..
cp scanner-menu.py /usr/local/bin/
cp menu*.yaml /usr/local/etc/
sudo cp systemd/* /etc/systemd/system/
sudo systemctl enable lcd
sudo systemctl enable scanner-menu
```
Examine and change `menu-c1.yaml` to adapt it to your needs/board.
