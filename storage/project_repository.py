from models.project import Project

class ProjectRepository:
    def __init__(self, database):
        self.db = database

    @staticmethod
    def _from_row(row):
        return Project(**row) if row else None

    def create(self, project):
        project_id = self.db.execute(
            "INSERT INTO projects(name,description,created_at,updated_at) VALUES(?,?,?,?)",
            (project.name, project.description, project.created_at, project.updated_at))
        project.id = project_id
        return project

    def get(self, project_id):
        return self._from_row(self.db.fetch_one("SELECT * FROM projects WHERE id=?", (project_id,)))

    def get_by_name(self, name):
        return self._from_row(self.db.fetch_one("SELECT * FROM projects WHERE name=?", (name,)))

    def list_all(self):
        return [self._from_row(row) for row in self.db.fetch_all("SELECT * FROM projects ORDER BY name")]

    def get_or_create_default(self):
        project = self.get_by_name("AI-LAB")
        return project if project else self.create(Project(id=None, name="AI-LAB",
            description="Progetto predefinito AI-LAB Studio"))
