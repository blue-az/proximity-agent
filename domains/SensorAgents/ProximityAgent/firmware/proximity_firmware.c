#include <stdint.h>

/* Register Map for I2C Address 0x24 */
#define PROXIMITY_I2C_ADDR 0x24
#define REG_STATUS 0x00
#define REG_DIST_H 0x01
#define REG_DIST_L 0x02

/* GPIO Threshold and Configuration */
#define DISTANCE_THRESHOLD_MM 150
#define GPIO_PIN_ALARM 5

/* Mock HAL/Register Access Functions */
extern void i2c_read(uint8_t dev_addr, uint8_t reg_addr, uint8_t *data, uint16_t len);
extern void i2c_write(uint8_t dev_addr, uint8_t reg_addr, uint8_t data);
extern void gpio_set(uint16_t pin, uint8_t state);

int main(void) {
    uint8_t status;
    uint8_t buffer[2];
    uint16_t distance;

    while (1) {
        /* 1. Poll Status Register */
        i2c_read(PROXIMITY_I2C_ADDR, REG_STATUS, &status, 1);

        /* Check bit 1 (Data Ready) */
        if (status & 0x02) {
            /* 2. Read Distance Registers */
            i2c_read(PROXIMITY_I2C_ADDR, REG_DIST_H, buffer, 2);
            distance = (buffer[0] << 8) | buffer[1];

            /* 3. Logic: Trigger GPIO if distance < 150mm */
            if (distance < DISTANCE_THRESHOLD_MM) {
                gpio_set(GPIO_PIN_ALARM, 1); // HIGH
            } else {
                gpio_set(GPIO_PIN_ALARM, 0); // LOW
            }

            /* 4. Acknowledge Sample by clearing Status Register */
            i2c_write(PROXIMITY_I2C_ADDR, REG_STATUS, 0x00);
        }

        /* Small delay to simulate loop timing */
        for (volatile int i = 0; i < 1000; i++);
    }

    return 0;
}
