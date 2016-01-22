#include <Python.h>

#include "gpio_utils.h"
#include <wiringPi.h>

static PyObject *Dht11Error;

static PyObject * init_module(PyObject * self, PyObject * args) {
  int retval = wiringPiSetup();
  return Py_BuildValue("{si}", "retval", retval);
}

static PyObject *
dht11_read(PyObject * self, PyObject * args) {
  const int pin;

  if (piBoardRev() == 1) {
    return Py_BuildValue("{si}", "success", 0);
  }

  if (!PyArg_ParseTuple(args, "i", &pin)) {
    return NULL;
  }

  int temp = 0;
  int humidity = 0;
    
  int retval = read_dht11(pin, 50, &temp, &humidity);
  
  return Py_BuildValue("{sisisi}", "success", retval ==1, "t", temp, "h", humidity);
}

int rain_count = 0;
int wind_count = 0;

int wind_i, rain_i = 0;
unsigned int last_wind[5] = {0, 0, 0, 0, 0};
unsigned int last_rain[5] = {0, 0, 0, 0, 0};


void wind_interrupt(void){
  wind_count++;
  printf("Windy %d\n", wind_count);
  last_wind[(wind_i++)%5] = millis();
}

void rain_interrupt(void) {
  rain_count++;
  printf("Rainy %d\n", rain_count);
  last_rain[(rain_i++)%5] = millis();
}

static PyObject *
get_rain_count(PyObject * self, PyObject * args) {
  return Py_BuildValue("{si}", "rain_count", rain_count);
}

static PyObject *
get_wind_count(PyObject * self, PyObject * args) {
  return Py_BuildValue("{si}", "wind_count", wind_count);
}

static PyObject *
setup_rain_sensor(PyObject * self, PyObject * args) {
  if (piBoardRev() == 2) {
    pinMode(28, INPUT);
    pullUpDnControl(28, PUD_UP);
    wiringPiISR(28, INT_EDGE_FALLING, rain_interrupt);
    return Py_BuildValue("{si}", "value", 42);
  } else {
    return Py_BuildValue("{si}", "value", -1);
  }
}

static PyObject *
setup_wind_sensor(PyObject * self, PyObject * args) {
  if (piBoardRev() == 2) {
    pinMode(29, INPUT);
    pullUpDnControl(29, PUD_UP);
    wiringPiISR(29, INT_EDGE_FALLING, wind_interrupt);
    return Py_BuildValue("{si}", "value", 42);
  } else {
    return Py_BuildValue("{si}", "value", -1);
  }
}



static PyMethodDef GPIOMethods[] = {
  { "initialize", init_module, METH_VARARGS, "" },
  {"read_dht11",  dht11_read, METH_VARARGS,
   "execute dht11 read."},
  {"setup_rain_sensor", setup_rain_sensor, METH_VARARGS,
   "setup rain sensor interrupt"},
  {"setup_wind_sensor", setup_wind_sensor, METH_VARARGS,
   "setup wind sensor interrupt"},
  {"get_rain_count", get_rain_count, METH_VARARGS, "get rain count"},
  {"get_wind_count", get_wind_count, METH_VARARGS, "get wind count"},

  {NULL, NULL, 0, NULL}        /* Sentinel */
};


static struct PyModuleDef dht11module = {
   PyModuleDef_HEAD_INIT,
   "gpio",   /* name of module */
   NULL, /* module documentation, may be NULL */
   -1,       /* size of per-interpreter state of the module,
                or -1 if the module keeps state in global variables. */
   GPIOMethods
};

PyMODINIT_FUNC
PyInit_gpio(void)
{
    PyObject *m;

    m = PyModule_Create(&dht11module);
    if (m == NULL)
        return NULL;

    Dht11Error = PyErr_NewException("gpio.error", NULL, NULL);
    Py_INCREF(Dht11Error);
    PyModule_AddObject(m, "error", Dht11Error);
    return m;
}

int main(int argc, char *argv[]) {
  PyImport_AppendInittab("gpio", PyInit_gpio);

  Py_SetProgramName(L"GPIO extensions");
  Py_Initialize();

  PyImport_ImportModule("gpio");
  
  return 0;
}
