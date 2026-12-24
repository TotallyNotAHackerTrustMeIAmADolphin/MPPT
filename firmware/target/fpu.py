# PlatformIO builds stm32cube projects without the floating point unit. The linker needs the flags too, build_flags does not reach it.
Import("env")
FLAGS = ["-mfpu=fpv4-sp-d16", "-mfloat-abi=hard"]
env.Append(ASFLAGS=FLAGS, CCFLAGS=FLAGS, LINKFLAGS=FLAGS)
