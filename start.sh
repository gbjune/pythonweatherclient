#!/bin/sh

DIR=$(dirname $(readlink -f $0))
cd $DIR

. venv/bin/activate

./PythonWeatherClient.py $1 $2 2>&1 >> /var/log/thermallog

