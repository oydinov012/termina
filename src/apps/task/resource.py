import json

from import_export import fields, resources
from import_export.widgets import JSONWidget, ManyToManyWidget

from apps.task.models import TaskCategory, TaskTemplate


class StructureWidget(JSONWidget):
    """CSV/XLSX'da matn, JSON/YAML'da tayyor obyekt keladi. Bo'sh katak: {}."""

    def clean(self, value, row=None, **kwargs):
        if value is None or (isinstance(value, str) and not value.strip()):
            return {}
        if isinstance(value, (dict, list)):
            return value
        try:
            return json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"target_structure JSON emas: {exc}") from exc


class StrictManyToManyWidget(ManyToManyWidget):
    """Bazada yo'q kategoriya nomi jim tashlab ketilmaydi, xato beradi."""

    def clean(self, value, row=None, **kwargs):
        if not value:
            return self.model.objects.none()
        names = [n.strip() for n in str(value).split(self.separator) if n.strip()]
        found = self.model.objects.filter(**{f"{self.field}__in": names})
        unknown = sorted(set(names) - {getattr(obj, self.field) for obj in found})
        if unknown:
            raise ValueError(f"Bunday kategoriya yo'q: {', '.join(unknown)}")
        return found


class TaskResource(resources.ModelResource):
    target_structure = fields.Field(
        column_name="target_structure", attribute="target_structure", widget=StructureWidget(),
    )
    categories = fields.Field(
        column_name="categories",
        attribute="categories",
        widget=StrictManyToManyWidget(TaskCategory, field="name", separator=","),
    )

    class Meta:
        model = TaskTemplate
        # `id` ataylab yo'q: fayldagi id bazadagi boshqa topshiriqni ustidan yozib yubormasin.
        # Qatorlar `title` bo'yicha topiladi: bor bo'lsa yangilanadi, yo'q bo'lsa yaratiladi.
        fields = (
            "title", "description", "target_structure", "command",
            "expected_output", "level", "type", "difficulty", "categories",
            "xp", "is_active",
        )
        import_id_fields = ("title",)
        clean_model_instances = True
        skip_unchanged = True
        report_skipped = True
