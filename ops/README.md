# Pally ops scripts

Scripts under ops/ are run on the live API container by the ops-run workflow (workflow_dispatch: script, arg).
Each script prints one line of JSON (or B64ZIP:<base64 zlib json>) read back from the run log.
