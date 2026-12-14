from django.contrib import admin

from badil.web.models import Conversation, Message, Session


class MessageInline(admin.TabularInline):
    model = Message
    fields = ("role", "content", "written_by", "created_at")
    readonly_fields = fields
    extra = 0
    can_delete = False

    @admin.display(description="rédigé par")
    def written_by(self, message: Message) -> str:
        return (message.payload or {}).get("written_by", "")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "message_count", "updated_at")
    list_filter = ("updated_at",)
    search_fields = ("title", "user__email", "messages__content")
    inlines = [MessageInline]

    @admin.display(description="messages")
    def message_count(self, conversation: Conversation) -> int:
        return conversation.messages.count()


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("short_content", "role", "intent", "written_by", "conversation", "created_at")
    list_filter = ("role", "created_at")
    search_fields = ("content",)
    readonly_fields = ("conversation", "role", "content", "payload", "created_at")

    @admin.display(description="message")
    def short_content(self, message: Message) -> str:
        return message.content[:80]

    @admin.display(description="type de question")
    def intent(self, message: Message) -> str:
        return (message.payload or {}).get("type", "")

    @admin.display(description="rédigé par")
    def written_by(self, message: Message) -> str:
        return (message.payload or {}).get("written_by", "")


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("user", "expires_at")
    readonly_fields = ("user", "expires_at")
    exclude = ("token_hash",)
