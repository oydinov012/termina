from import_export import fields, resources
from import_export.widgets import ManyToManyWidget

from apps.task.models import TaskCategory, TaskTemplate


class TaskResource(resources.ModelResource):
    categories = fields.Field(
        column_name="categories",
        attribute="categories",
        widget=ManyToManyWidget(TaskCategory, field="name", separator=","),
    )

    class Meta:
        model = TaskTemplate
        fields = (
            "id", "title", "description", "target_structure", "command",
            "expected_output", "level", "type", "difficulty", "categories",
            "xp", "is_active",
        )
        import_id_fields = ("title",)
