import platform

GPIO17 = 17
GPIO18 = 18

motor_state = False
buzzer_active = False
_hw = False
_pwm = None
GPIO = None

try:
    if platform.machine() != 'x86_64':
        import RPi.GPIO as _GPIO
        GPIO = _GPIO
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(GPIO17, GPIO.OUT, initial=GPIO.HIGH)
        GPIO.setup(GPIO18, GPIO.OUT)
        _pwm = GPIO.PWM(GPIO18, 1000)
        _pwm.start(0)
        _hw = True
except Exception:
    _hw = False


def motor_on():
    global motor_state
    motor_state = True
    if _hw:
        GPIO.output(GPIO17, GPIO.LOW)


def motor_off():
    global motor_state
    motor_state = False
    if _hw:
        GPIO.output(GPIO17, GPIO.HIGH)


def buzzer_start(duty):
    global buzzer_active
    buzzer_active = True
    if _hw and _pwm:
        _pwm.ChangeDutyCycle(max(0, min(100, duty)))


def buzzer_stop():
    global buzzer_active
    buzzer_active = False
    if _hw and _pwm:
        _pwm.ChangeDutyCycle(0)


def cleanup():
    motor_off()
    buzzer_stop()
    if _hw and _pwm:
        _pwm.stop()
    if _hw and GPIO:
        GPIO.cleanup()
