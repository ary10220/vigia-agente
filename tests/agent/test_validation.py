"""Tests de validación de uploads.

Verifica extensiones permitidas, límite de tamaño y comportamiento
de save/get/delete en UploadStore.
"""

from io import BytesIO

import pytest

from agent.uploads import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, UploadStore


class TestUploadValidation:
    """Validación de extensión y tamaño al subir."""

    def test_allowed_extensions(self, tmp_uploads):
        """Las 3 extensiones permitidas se aceptan."""
        for ext in [".mp4", ".avi", ".mov"]:
            stream = BytesIO(b"\x00" * 100)
            upload = tmp_uploads.save(f"video{ext}", stream)
            assert upload.extension == ext

    def test_rejected_extension(self, tmp_uploads):
        """Extensión no permitida lanza ValueError."""
        with pytest.raises(ValueError, match="Extensión no permitida"):
            tmp_uploads.save("video.wmv", BytesIO(b"\x00" * 100))

    def test_max_size(self, tmp_uploads):
        """Video que excede 100 MB lanza ValueError."""
        # Generar un stream que apenas pase el límite
        big_stream = BytesIO(b"\x00" * (MAX_UPLOAD_BYTES + 1024))
        with pytest.raises(ValueError, match="excede el máximo"):
            tmp_uploads.save("video.mp4", big_stream)

    def test_size_within_limit(self, tmp_uploads):
        """Video dentro del límite se acepta."""
        stream = BytesIO(b"\x00" * 1024)
        upload = tmp_uploads.save("video.mp4", stream)
        assert upload.size == 1024


class TestUploadStore:
    """Operaciones del almacén de uploads."""

    def test_save_and_get(self, tmp_uploads):
        """Guardar y recuperar un video por upload_id."""
        stream = BytesIO(b"video content")
        upload = tmp_uploads.save("test.mp4", stream)

        retrieved = tmp_uploads.get(upload.upload_id)
        assert retrieved is not None
        assert retrieved.upload_id == upload.upload_id
        assert retrieved.sha256 == upload.sha256

    def test_get_nonexistent(self, tmp_uploads):
        """get() con id inexistente devuelve None."""
        assert tmp_uploads.get("u_000000000000") is None

    def test_delete(self, tmp_uploads):
        """delete() borra el archivo y devuelve True."""
        stream = BytesIO(b"video content")
        upload = tmp_uploads.save("test.avi", stream)
        assert tmp_uploads.delete(upload.upload_id) is True
        assert tmp_uploads.get(upload.upload_id) is None

    def test_delete_nonexistent(self, tmp_uploads):
        """delete() con id inexistente devuelve False."""
        assert tmp_uploads.delete("u_000000000000") is False

    def test_upload_id_format(self, tmp_uploads):
        """El upload_id tiene el formato u_ + 12 hex."""
        stream = BytesIO(b"\x00" * 100)
        upload = tmp_uploads.save("v.mp4", stream)
        assert upload.upload_id.startswith("u_")
        assert len(upload.upload_id) == 14  # u_ + 12 hex

    def test_disk_name_is_upload_id(self, tmp_uploads):
        """El nombre en disco es <upload_id><ext>, no el nombre original."""
        stream = BytesIO(b"\x00" * 100)
        upload = tmp_uploads.save("nombre_peligroso../../../etc.mp4", stream)
        assert upload.path.name == f"{upload.upload_id}.mp4"
