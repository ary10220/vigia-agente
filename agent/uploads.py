"""Almacén de videos subidos con validación y limpieza.

Guarda los videos con un upload_id único, valida extensión y tamaño,
y nunca usa el nombre original del usuario como ruta en disco.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

ALLOWED_EXTENSIONS: set[str] = {".mp4", ".avi", ".mov"}
MAX_UPLOAD_BYTES: int = 100 * 1024 * 1024  # 100 MB
CHUNK_SIZE: int = 64 * 1024  # 64 KB para copias incrementales


@dataclass(frozen=True)
class Upload:
    """Metadatos de un video subido exitosamente."""

    upload_id: str
    filename: str
    path: Path
    size: int
    sha256: str
    extension: str


class UploadStore:
    """Gestiona videos subidos en un directorio local.

    Args:
        directory: carpeta donde se guardan los archivos. Se crea si no existe.
    """

    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._dir.mkdir(parents=True, exist_ok=True)

    def save(self, filename: str, stream: BinaryIO) -> Upload:
        """Guarda un video validando extensión y tamaño.

        El nombre en disco es <upload_id><ext>: nunca se usa el nombre
        que mandó el usuario como ruta (seguridad).

        Args:
            filename: nombre original del archivo (solo para la extensión).
            stream: flujo binario con el contenido del video.

        Returns:
            Upload con los metadatos del archivo guardado.

        Raises:
            ValueError: extensión no permitida.
            ValueError: el archivo excede 100 MB.
        """
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(
                f"Extensión no permitida: {ext}. "
                f"Usar: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )

        upload_id = f"u_{os.urandom(6).hex()}"
        dest = self._dir / f"{upload_id}{ext}"

        digest = hashlib.sha256()
        size = 0

        with open(dest, "wb") as out:
            while True:
                chunk = stream.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    # Limpiar el archivo parcial y rechazar
                    out.close()
                    dest.unlink(missing_ok=True)
                    raise ValueError(
                        f"El video excede el máximo de {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
                    )
                digest.update(chunk)
                out.write(chunk)

        return Upload(
            upload_id=upload_id,
            filename=filename,
            path=dest,
            size=size,
            sha256=digest.hexdigest(),
            extension=ext,
        )

    def get(self, upload_id: str) -> Upload | None:
        """Busca un video por su upload_id.

        Args:
            upload_id: identificador asignado al guardar.

        Returns:
            Upload si existe, None si no se encuentra.
        """
        for ext in ALLOWED_EXTENSIONS:
            candidate = self._dir / f"{upload_id}{ext}"
            if candidate.is_file():
                stat = candidate.stat()
                # Calcular hash del archivo existente
                digest = hashlib.sha256()
                with open(candidate, "rb") as f:
                    while chunk := f.read(CHUNK_SIZE):
                        digest.update(chunk)
                return Upload(
                    upload_id=upload_id,
                    filename=candidate.name,
                    path=candidate,
                    size=stat.st_size,
                    sha256=digest.hexdigest(),
                    extension=ext,
                )
        return None

    def delete(self, upload_id: str) -> bool:
        """Borra un video del almacén.

        Args:
            upload_id: identificador del video a borrar.

        Returns:
            True si se borró, False si no existía.
        """
        for ext in ALLOWED_EXTENSIONS:
            candidate = self._dir / f"{upload_id}{ext}"
            if candidate.is_file():
                candidate.unlink()
                return True
        return False
