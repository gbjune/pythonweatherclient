#!/bin/sh

cd /home/geir/src/python/

. venv/bin/activate

/home/geir/src/python/PythonWeatherClient.py $1 $2 2>&1 > /var/log/thermallog

