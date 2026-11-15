from models.message import Message

class MessageRepository:
    def __init__(self, database):
        self.db = database

    @staticmethod
    def _from_row(row):
        return Message(**row) if row else None

    def create(self, message):
        message.id = self.db.execute(
            "INSERT INTO messages(conversation_id,role,content,model,created_at) VALUES(?,?,?,?,?)",
            (message.conversation_id, message.role, message.content, message.model, message.created_at))
        return message

    def list_for_conversation(self, conversation_id, limit=500):
        rows = self.db.fetch_all(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY id ASC LIMIT ?",
            (conversation_id, limit))
        return [self._from_row(row) for row in rows]

    def delete_for_conversation(self, conversation_id):
        self.db.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
