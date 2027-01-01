import os, tempfile
os.environ.setdefault("DIMWEIGHT_DB", os.path.join(tempfile.mkdtemp(prefix="dw-test-"), "test.db"))
