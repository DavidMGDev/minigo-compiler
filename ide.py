#!/usr/bin/env python
"""
Lanzador del IDE de Mini-GO.

Ejecutar:
    python ide.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'src'))

from minigo.gui import launch

if __name__ == '__main__':
    launch()
