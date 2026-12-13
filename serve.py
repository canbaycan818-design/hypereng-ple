# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""Entrypoint serving `harness.solve` over the PLE WebSocket protocol on `$PORT`."""

import harness
import taskbridge

if __name__ == "__main__":
  taskbridge.run(harness.solve)
