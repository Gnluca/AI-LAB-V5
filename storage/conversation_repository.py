from models.conversation import Conversation

class ConversationRepository:
    def __init__(self, database):
        self.db = database

    @staticmethod
    def _from_row(row):
        return Conversation(**row) if row else None

    def create(self, conversation):
        conversation.id = self.db.execute(
            "INSERT INTO conversations(project_id,title,created_at,updated_at) VALUES(?,?,?,?)",
            (conversation.project_id, conversation.title, conversation.created_at, conversation.updated_at))
        return conversation

    def get(self, conversation_id):
        return self._from_row(self.db.fetch_one("SELECT * FROM conversations WHERE id=?", (conversation_id,)))

    def list_for_project(self, project_id):
        return [self._from_row(row) for row in self.db.fetch_all(
            "SELECT * FROM conversations WHERE project_id=? ORDER BY updated_at DESC", (project_id,))]

    def get_or_create_default(self, project_id):
        rows = self.list_for_project(project_id)
        return rows[0] if rows else self.create(Conversation(
            id=None, project_id=project_id, title="Conversazione iniziale"))

    def touch(self, conversation_id):
        from models.project import utc_now
        self.db.execute("UPDATE conversations SET updated_at=? WHERE id=?",
                        (utc_now(), conversation_id))
