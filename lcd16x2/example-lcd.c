//------------------------------------------------------------------------------------------------------------
//
// ODROID-C 16x2 LCD / LED / Button Test Application.
//
// Defined port number is wiringPi port number.
//
// Compile : gcc -o <create excute file name> <source file name> -lwiringPi -lwiringPiDev -lpthread
// Run : sudo ./<created excute file name>
//
//------------------------------------------------------------------------------------------------------------
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
 
#include <unistd.h>
#include <string.h>
#include <time.h>
 
#include <wiringpi2/wiringPi.h>
#include <wiringPiI2C.h>
#include <wiringSerial.h>
#include <lcd.h>
 
//------------------------------------------------------------------------------------------------------------
//
// Global handle Define
//
//------------------------------------------------------------------------------------------------------------
 
//------------------------------------------------------------------------------------------------------------
//
// LCD:
//
//------------------------------------------------------------------------------------------------------------
#define LCD_ROW             2   // 16 Char
#define LCD_COL             16  // 2 Line
#define LCD_BUS             4   // Interface 4 Bit mode
#define LCD_UPDATE_PERIOD   300 // 300ms
 
static unsigned char lcdFb[LCD_ROW][LCD_COL] = {0, };
 
static int lcdHandle  = 0;
static int lcdDispPos = 0;
 
#define PORT_LCD_RS     7
#define PORT_LCD_E      0
#define PORT_LCD_D4     2
#define PORT_LCD_D5     3
#define PORT_LCD_D6     1
#define PORT_LCD_D7     4
 
unsigned char lcdDispString[LCD_ROW][LCD_COL+1] = {
    //1234567890123456
     " Hello! ODROID! ",
     " - HardKernel - ",
};
 
//------------------------------------------------------------------------------------------------------------
//
// LCD Update Function:
//
//------------------------------------------------------------------------------------------------------------
static void lcd_update (void)
{
    int i, j;
 
    memset((void *)&lcdFb, ' ', sizeof(lcdFb));
 
    if(lcdDispPos)    lcdDispPos %= LCD_COL; 
    
    // LCD Display Shift
    if(lcdDispPos < 0)  {
        strncpy(&lcdFb[0][abs(lcdDispPos)], &lcdDispString[0][0], LCD_COL - abs(lcdDispPos));
        strncpy(&lcdFb[1][abs(lcdDispPos)], &lcdDispString[1][0], LCD_COL - abs(lcdDispPos));
    }
    else    {
        strncpy(&lcdFb[0][0], &lcdDispString[0][lcdDispPos], LCD_COL - lcdDispPos);
        strncpy(&lcdFb[1][0], &lcdDispString[1][lcdDispPos], LCD_COL - lcdDispPos);
    }
 
    for(i = 0; i < LCD_ROW; i++)    {
 
        lcdPosition (lcdHandle, 0, i);
 
        for(j = 0; j < LCD_COL; j++)    lcdPutchar(lcdHandle, lcdFb[i][j]);
    }
}
 
//------------------------------------------------------------------------------------------------------------
//
// system init
//
//------------------------------------------------------------------------------------------------------------
int system_init(void)
{
    int i;
 
    // LCD Init   
    lcdHandle = lcdInit (LCD_ROW, LCD_COL, LCD_BUS,
                         PORT_LCD_RS, PORT_LCD_E,
                         PORT_LCD_D4, PORT_LCD_D5, PORT_LCD_D6, PORT_LCD_D7, 0, 0, 0, 0);
 
    if(lcdHandle < 0)   {
        fprintf(stderr, "%s : lcdInit failed!\n", __func__);    return -1;
    }
 
    // GPIO Init(LED Port ALL Output)
    //for(i = 0; i < MAX_LED_CNT; i++)    {
    //    pinMode (ledPorts[i], OUTPUT);  pullUpDnControl (PORT_BUTTON1, PUD_OFF);
    //}
 
    // Button Pull Up Enable.
    //pinMode (PORT_BUTTON1, INPUT);    pullUpDnControl (PORT_BUTTON1, PUD_UP);
    //pinMode (PORT_BUTTON2, INPUT);    pullUpDnControl (PORT_BUTTON2, PUD_UP);
 
    return  0;
 }
 
// print the display buffer to STDERR
void debug_dump_lcd_buffer(void)
{
    for (int r = 0; r < LCD_ROW; ++r) {
        fprintf(stderr, "ROW %d bytes: ", r);
        for (int c = 0; c < LCD_COL; ++c) {
            unsigned char b = lcdDispString[r][c];
            fprintf(stderr, "%02X ", b);
        }
        fprintf(stderr, "   ASCII: '");
        for (int c = 0; c < LCD_COL; ++c) {
            unsigned char b = lcdDispString[r][c];
            /* printable ASCII range is 0x20..0x7E */
            fputc((b >= 0x20 && b <= 0x7E) ? b : '?', stderr);
        }
        fprintf(stderr, "'\n");
    }
}

//------------------------------------------------------------------------------------------------------------
//
// Start Program
//
//------------------------------------------------------------------------------------------------------------
int main (int argc, char *argv[])
{
    char *lines[2] = {NULL, NULL};
    size_t len = 0;
    ssize_t read;
    char *line = NULL;

    // Read all lines from stdin, keeping only the last two
    while ((read = getline(&line, &len, stdin)) != -1) {
        // Remove trailing newline
        if (read > 0 && line[read - 1] == '\n')
            line[--read] = '\0';

        free(lines[0]);
        lines[0] = lines[1];
        lines[1] = strdup(line);
    }
    free(line);
    
    // Default empty lines if not provided
    if (!lines[0]) lines[0] = strdup("");
    if (!lines[1]) lines[1] = strdup("");

    //int timer = 0 ;
 
    wiringPiSetup ();
 
    if (system_init() < 0)
    {
        fprintf (stderr, "%s: System Init failed\n", __func__);     return -1;
    }
 
    // Prepare LCD text buffer
    //unsigned char lcdDispString[LCD_ROW][LCD_COL + 1];
    memset(lcdDispString, ' ', sizeof(lcdDispString));

    for (int i = 0; i < LCD_ROW; i++) {
    	const char *src = (i == 0) ? lines[0] : lines[1];
    	size_t srclen = strlen(src);

	// FILL WITH SPACES, not zeros
        for (int j = 0; j < LCD_COL; j++)
            lcdDispString[i][j] = ' ';
	//printf("Line %i, after fill with spaces", i);
    	//debug_dump_lcd_buffer();
    
	/* Copy raw bytes do NOT use strncpy (it pads with NULs) */
        size_t copylen = (srclen > (size_t)LCD_COL) ? (size_t)LCD_COL : srclen;
        if (copylen > 0)
            memcpy(lcdDispString[i], src, copylen);

	// Copy up to LCD_COL characters
    	//strncpy((char *)lcdDispString[i], src, LCD_COL);
    	lcdDispString[i][LCD_COL] = '\0';

    	// If truncated, mark last char as '+'
    	if (srclen > LCD_COL)
        	lcdDispString[i][LCD_COL - 1] = '+';
 	
    }
    debug_dump_lcd_buffer();
 
    // lcd update
    lcd_update();
 
    return 0 ;
}
 
//------------------------------------------------------------------------------------------------------------
//------------------------------------------------------------------------------------------------------------
