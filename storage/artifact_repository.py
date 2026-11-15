from models.artifact import Artifact

class ArtifactRepository:
    def __init__(self, database):
        self.db = database

    @staticmethod
    def _from_row(row):
        return Artifact(**row) if row else None

    def create(self, artifact):
        artifact.id = self.db.execute(
            """INSERT INTO artifacts(project_id,conversation_id,name,artifact_type,content,file_path,created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (artifact.project_id, artifact.conversation_id, artifact.name, artifact.artifact_type,
             artifact.content, artifact.file_path, artifact.created_at))
        return artifact

    def get(self, artifact_id):
        return self._from_row(self.db.fetch_one("SELECT * FROM artifacts WHERE id=?", (artifact_id,)))

    def list_for_project(self, project_id):
        return [self._from_row(row) for row in self.db.fetch_all(
            "SELECT * FROM artifacts WHERE project_id=? ORDER BY created_at DESC", (project_id,))]

    def delete(self, artifact_id):
        self.db.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))
