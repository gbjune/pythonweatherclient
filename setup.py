from distutils.core import setup, Extension

module1 = Extension("dht11", 
                    sources = ['dht11module.c', 'dht11.c'],
                    libraries = ['wiringPi'])

setup (name = 'dht11',
       version = '1.1',
       description = 'DHT11 driver',
       ext_modules = [module1])
