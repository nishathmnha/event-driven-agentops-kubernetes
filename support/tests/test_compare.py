import json
from support.tools.compare import compare
import pytest


def test_comparison(tmp_path, capsys):
    for name, workers in (("fixed-a",1), ("scaled-b",3)):
        row = dict(submitted=30,completed=30,failed=0,pending=0,run=name,
                   workers_used=workers,batch_seconds=150/workers,p95_seconds=145/workers)
        (tmp_path/(name+".json")).write_text(json.dumps(row), encoding="utf-8-sig")
    compare(tmp_path)
    assert "Speedup=3.00x" in capsys.readouterr().out
    row.update(completed=29, failed=1)
    (tmp_path/(name+".json")).write_text(json.dumps(row))
    with pytest.raises(ValueError):
        compare(tmp_path)
