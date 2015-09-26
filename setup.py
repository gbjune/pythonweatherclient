from distutils.core import setup, Extension

module1 = Extension("gpio", 
                    sources = ['gpio_module.c', 'gpio_utils.c'],
                    libraries = ['wiringPi'],
                    extra_compile_args = ['-std=gnu99', '-pedantic'] )

setup (name = 'gpio',
       version = '1.1',
       description = 'gpio extensions driver',
       ext_modules = [module1])
