#!/usr/bin/env python
"""Runs the Django tests. Pass a test label or --help for Django's test options."""

import sys

from manage import main

if __name__ == '__main__':
    main([sys.argv[0], 'test', *sys.argv[1:]])
