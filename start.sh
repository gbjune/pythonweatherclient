#!/bin/sh

cd /home/geir/src/python_measuring/

. venv/bin/activate

./PythonWeatherClient.py $1 $2 2>&1 >> /var/log/thermallog

