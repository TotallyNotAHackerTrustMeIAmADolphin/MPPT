/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Header for main.c file.
  *                   This file contains the common defines of the application.
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32g4xx_hal.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Exported types ------------------------------------------------------------*/
/* USER CODE BEGIN ET */

/* USER CODE END ET */

/* Exported constants --------------------------------------------------------*/
/* USER CODE BEGIN EC */

/* USER CODE END EC */

/* Exported macro ------------------------------------------------------------*/
/* USER CODE BEGIN EM */

/* USER CODE END EM */

/* Exported functions prototypes ---------------------------------------------*/
void Error_Handler(void);

/* USER CODE BEGIN EFP */

/* USER CODE END EFP */

/* Private defines -----------------------------------------------------------*/
#define VBUS_SENSE_Pin GPIO_PIN_13
#define VBUS_SENSE_GPIO_Port GPIOC
#define NTC_TEMP_Pin GPIO_PIN_0
#define NTC_TEMP_GPIO_Port GPIOC
#define GPIO5_AIN_Pin GPIO_PIN_1
#define GPIO5_AIN_GPIO_Port GPIOC
#define GPIO4_AIN_Pin GPIO_PIN_2
#define GPIO4_AIN_GPIO_Port GPIOC
#define GPIO2_Pin GPIO_PIN_3
#define GPIO2_GPIO_Port GPIOC
#define I_OUT_SENSE_Pin GPIO_PIN_0
#define I_OUT_SENSE_GPIO_Port GPIOA
#define I_L_SENSE_Pin GPIO_PIN_1
#define I_L_SENSE_GPIO_Port GPIOA
#define UART_TX_Pin GPIO_PIN_2
#define UART_TX_GPIO_Port GPIOA
#define UART_RX_Pin GPIO_PIN_3
#define UART_RX_GPIO_Port GPIOA
#define V_OUT_SENSE_Pin GPIO_PIN_7
#define V_OUT_SENSE_GPIO_Port GPIOA
#define NTC_FET_B_Pin GPIO_PIN_4
#define NTC_FET_B_GPIO_Port GPIOC
#define NTC_FET_Pin GPIO_PIN_1
#define NTC_FET_GPIO_Port GPIOB
#define I_L_SENSE_REVERSE_Pin GPIO_PIN_11
#define I_L_SENSE_REVERSE_GPIO_Port GPIOB
#define V_IN_SENSE_Pin GPIO_PIN_13
#define V_IN_SENSE_GPIO_Port GPIOB
#define GPIO6_AIN_Pin GPIO_PIN_15
#define GPIO6_AIN_GPIO_Port GPIOB
#define FAN_PWM_Pin GPIO_PIN_6
#define FAN_PWM_GPIO_Port GPIOC
#define GPIO3_Pin GPIO_PIN_7
#define GPIO3_GPIO_Port GPIOC
#define PWM_BH_Pin GPIO_PIN_8
#define PWM_BH_GPIO_Port GPIOC
#define PWM_BL_Pin GPIO_PIN_9
#define PWM_BL_GPIO_Port GPIOC
#define PWM_AH_Pin GPIO_PIN_8
#define PWM_AH_GPIO_Port GPIOA
#define PWM_AL_Pin GPIO_PIN_9
#define PWM_AL_GPIO_Port GPIOA
#define SWDIO_Pin GPIO_PIN_13
#define SWDIO_GPIO_Port GPIOA
#define SWCLK_Pin GPIO_PIN_14
#define SWCLK_GPIO_Port GPIOA
#define I2C_SCL_Pin GPIO_PIN_15
#define I2C_SCL_GPIO_Port GPIOA
#define LED_STATUS_Pin GPIO_PIN_12
#define LED_STATUS_GPIO_Port GPIOC
#define SWO_Pin GPIO_PIN_3
#define SWO_GPIO_Port GPIOB
#define GPIO1_Pin GPIO_PIN_4
#define GPIO1_GPIO_Port GPIOB
#define I2C_SDA_Pin GPIO_PIN_9
#define I2C_SDA_GPIO_Port GPIOB

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
