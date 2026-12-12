"""Desktop GUI (CMP-GUI): a front end over the engine operation catalogue.

The GUI holds no capability of its own (DSN-GUI-010): everything it offers is an
operation of ``ectt.api.catalogue``, and it shows the CLI command that performs
the same thing (TOOL-UIX-010, TOOL-UIX-330). The Qt widgets live in
``ectt.gui.window`` and need the optional ``gui`` extra (PySide6); the
command-line building in ``ectt.gui.commandline`` does not.
"""
