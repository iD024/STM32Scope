# Host-side unit tests for hardware-independent firmware code.
#   make -C firmware/tests          (needs any C11 compiler: cc, gcc or clang)
CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
INC = -I../Core/Inc

all: test_scpi
	./test_scpi

test_scpi: test_scpi.c ../Core/Src/scpi_parser.c ../Core/Src/crc16.c
	$(CC) $(CFLAGS) $(INC) -o $@ $^

clean:
	rm -f test_scpi

.PHONY: all clean
