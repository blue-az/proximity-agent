# Makefile for Proximity Oracle Firmware
# Requires: arm-none-eabi-gcc

CC = /home/blueaz/.arduino15/packages/adafruit/tools/arm-none-eabi-gcc/9-2019q4/bin/arm-none-eabi-gcc
CPU = -mcpu=cortex-m4 -mthumb
CFLAGS = $(CPU) -O0 -Wall -g -I.
LDFLAGS = -T /home/blueaz/Python/Evaluation/labwired-core/target/thumbv7em-none-eabi/release/build/firmware-f401-demo-f99c053d177fc4bd/out/minimal.ld -specs=nosys.specs

SRC = proximity_firmware.c
OBJ = $(SRC:.c=.o)
ELF = proximity_firmware.elf

all: $(ELF)

$(ELF): $(OBJ)
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $^

clean:
	rm -f $(OBJ) $(ELF)
