CC      = gcc
CFLAGS  = -I/usr/include/wiringpi2
LDFLAGS = -lwiringPi -lwiringPiDev -lpthread

TARGET  = lcd
SRC     = example-lcd.c

all: $(TARGET)

$(TARGET): $(SRC)
		$(CC) -o $(TARGET) $(SRC) $(CFLAGS) $(LDFLAGS)

install: $(TARGET)
		install -m 755 $(TARGET) /usr/local/bin/

clean:
		rm -f $(TARGET)
