"""Old name of ursoDATA. `import ursoobject` keeps working and gives the ursodata package."""
import sys as _sys
import ursodata as _ud
_sys.modules[__name__] = _ud
