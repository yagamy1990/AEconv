# -*- coding: utf-8 -*-
"""AEconv — точка входа мини-программы (окно без консоли)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if "--to" in sys.argv:
    import ae_downgrade
    ae_downgrade.cli(sys.argv[1:])
else:
    import ae_gui
    ae_gui.main(sys.argv[1:])
