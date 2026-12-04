from __future__ import annotations

import os
from pathlib import Path
import shutil
import zipfile

from ecolens.databases.schema import DatabaseInfo


def inspect_zolca_archive(zolca_path: Path) -> DatabaseInfo:
    """Inspect a .zolca Apache Derby archive and report available access paths."""
    db_id = zolca_path.stem.lower().replace(" ", "_")
    derby_jar = os.environ.get("ECOLENS_DERBY_JAR")
    java_bin = shutil.which("java")

    is_derby = False
    try:
        with zipfile.ZipFile(zolca_path) as z:
            is_derby = any(n.startswith("seg0/") for n in z.namelist())
    except Exception:
        is_derby = False

    if is_derby and derby_jar and Path(derby_jar).exists() and java_bin:
        note = (
            "Apache Derby .zolca detected with ECOLENS_DERBY_JAR configured. "
            "Ready for JDBC bridge extraction."
        )
    elif is_derby:
        note = (
            "Apache Derby binary database (.zolca). To load all processes/methods natively in EcoLens, "
            "either export it from openLCA as JSON-LD (.zip) into data/databases/, or set ECOLENS_DERBY_JAR "
            "to a derby.jar + derbytools.jar path."
        )
    else:
        note = "Unrecognized .zolca archive layout."

    return DatabaseInfo(
        id=db_id,
        name=zolca_path.stem,
        format="zolca_derby",
        source_file=zolca_path.name,
        available=False,
        indexed=False,
        process_count=0,
        method_count=0,
        category_count=0,
        note=note,
    )
