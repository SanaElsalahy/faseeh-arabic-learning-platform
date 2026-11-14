"""Sources that must NOT enter the curriculum.

* ArabiaWikiReading - no licence on its dataset page: every record is quarantined.
* UD Arabic-PADT - CC BY-NC-SA 3.0: non-commercial, and the pipeline output carries no real
  grammar teaching content: every record is quarantined.

The quarantine importers run the normal :meth:`BaseImporter.accept` path, so the licence gate
itself is what rejects the records.
"""

from __future__ import annotations

from typing import Iterable, Optional

from app.content.models import ContentRecord
from app.data.importers.base import BaseImporter, RawSourceUnavailable, read_jsonl


class _PipelineQuarantineImporter(BaseImporter):
    pipeline_file = ""

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        path = self.ctx.pipeline_dir / self.pipeline_file
        if not path.is_file():
            raise RawSourceUnavailable(f"{path} not found")
        self.report.raw_location = f"team pipeline output: {self.pipeline_file}"
        for row in read_jsonl(path):
            self.report.read += 1
            self.accept({"id": row.get("id", "?"), "source_id": row.get("id", "?")})
        self.report.notes.append(f"all records rejected by the licence gate "
                                 f"({self.meta.get('license')}); none written to processed/")
        return []


class WikiReadingImporter(_PipelineQuarantineImporter):
    name = "wikireading"
    source = "wikireading"
    pipeline_file = "passages_wikireading.jsonl"


class PadtImporter(_PipelineQuarantineImporter):
    name = "padt"
    source = "padt"
    pipeline_file = "sentences_padt.jsonl"
