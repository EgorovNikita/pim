"""Read only the wire artifact and the locally supplied query and policy."""

import sys
from pathlib import Path

from pim.core import dumps, loads
from pim.exchange import receive
from pim.reader import replay

history = receive(sys.argv[1], Path(sys.argv[2]))
query, policy = loads(sys.stdin.buffer.read())
sys.stdout.buffer.write(dumps([history, replay(history, query, policy)]).encode())
