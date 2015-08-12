#include <Python.h>

#include "dht11.h"
#include <wiringPi.h>

static PyObject *Dht11Error;

static int isSetup = 0;

static PyObject *
dht11_read(PyObject * self, PyObject * args) {
  const int pin;

  if (!PyArg_ParseTuple(args, "i", &pin)) {
    return NULL;
  }

  int temp = 0;
  int humidity = 0;
  int retval = 0;
  int success = 1;
  if (isSetup == 0) {
    if (wiringPiSetup() == -1) {
      printf("Error running wiringPiSetup\n");
      success = 0;
    } else {
      isSetup = 1;
    }
  }
  if (success) {
    retval = read_dht11(pin, 50, &temp, &humidity);
  }
  return Py_BuildValue("{sisisi}", "success", retval ==1, "t", temp, "h", humidity);
}


static PyMethodDef Dht11Methods[] = {
    {"read",  dht11_read, METH_VARARGS,
     "Execute a shell command."},
    {NULL, NULL, 0, NULL}        /* Sentinel */
};


static struct PyModuleDef dht11module = {
   PyModuleDef_HEAD_INIT,
   "dht11",   /* name of module */
   NULL, /* module documentation, may be NULL */
   -1,       /* size of per-interpreter state of the module,
                or -1 if the module keeps state in global variables. */
   Dht11Methods
};

PyMODINIT_FUNC
PyInit_dht11(void)
{
    PyObject *m;

    m = PyModule_Create(&dht11module);
    if (m == NULL)
        return NULL;

    Dht11Error = PyErr_NewException("dht11.error", NULL, NULL);
    Py_INCREF(Dht11Error);
    PyModule_AddObject(m, "error", Dht11Error);
    return m;
}

int main(int argc, char *argv[]) {
  PyImport_AppendInittab("dht11", PyInit_dht11);

  Py_SetProgramName(argv[0]);
  Py_Initialize();

  PyImport_ImportModule("dht11");
  
  return 0;
}
