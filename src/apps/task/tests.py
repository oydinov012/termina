from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from apps.task.models import Profile, Task, TaskTemplate
from apps.task.services import ProgressManager, TaskEngine


class SeedTests(TestCase):
    def test_seed_is_idempotent(self):
        call_command("seed_tasks", verbosity=0)
        count = TaskTemplate.objects.count()
        call_command("seed_tasks", verbosity=0)
        self.assertEqual(TaskTemplate.objects.count(), count)
        self.assertGreaterEqual(count, 10)


class TaskEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ali", password="x")
        call_command("seed_tasks", verbosity=0)

    def test_level_matches_profile(self):
        self.assertEqual(TaskEngine.generate(self.user).level, 1)
        Profile.objects.filter(user=self.user).update(level=3)
        self.assertEqual(TaskEngine.generate(self.user).level, 3)

    def test_high_level_falls_back_to_highest_available(self):
        Profile.objects.filter(user=self.user).update(level=9)
        self.assertEqual(TaskEngine.generate(self.user).level, 3)

    def test_prefers_not_completed_templates(self):
        templates = list(TaskTemplate.objects.filter(level=1))
        for template in templates[1:]:
            Task.objects.create(user=self.user, template=template, level=1, title=template.title,
                                description="", target_structure={}, status="completed")
        self.assertEqual(TaskEngine.generate(self.user).template, templates[0])

    def test_copies_expected_output(self):
        template = TaskTemplate.objects.get(title="Hostname")
        TaskTemplate.objects.exclude(pk=template.pk).update(is_active=False)
        self.assertEqual(TaskEngine.generate(self.user).expected_output, "termina")


class ProgressManagerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ali", password="x")
        self.profile = self.user.profile

    def task(self):
        return Task.objects.create(user=self.user, level=1, title="T", description="", target_structure={}, xp=7)

    def test_failure_resets_streak(self):
        ProgressManager.update(self.profile, self.task(), True)
        result = ProgressManager.update(self.profile, self.task(), False)
        self.assertEqual((result["streak"], result["xp"], self.profile.failed_attempts), (0, 7, 1))

    def test_max_level(self):
        self.profile.level = Profile.MAX_LEVEL
        for _ in range(5):
            result = ProgressManager.update(self.profile, self.task(), True)
        self.assertEqual(result["level"], Profile.MAX_LEVEL)
        self.assertFalse(result["level_up"])


class AdminImportTests(TestCase):
    """Admin paneldagi Import tugmasi orqali shablon yuklash."""

    URL = "/admin/task/tasktemplate/import/"
    CONFIRM_URL = "/admin/task/tasktemplate/process_import/"

    def setUp(self):
        from apps.task.models import TaskCategory
        admin = User.objects.create_superuser("admin", "admin@mail.uz", "x")
        self.client.force_login(admin)
        TaskCategory.objects.create(name="Fayllar", slug="fayllar")
        TaskCategory.objects.create(name="Matn", slug="matn")

    def format_index(self, name):
        from django.contrib import admin as dj_admin
        formats = dj_admin.site._registry[TaskTemplate].get_import_formats()
        return [f.__name__ for f in formats].index(name)

    def upload(self, filename, content, fmt):
        from django.core.files.uploadedfile import SimpleUploadedFile
        response = self.client.post(self.URL, {
            "format": self.format_index(fmt),
            "import_file": SimpleUploadedFile(filename, content),
        })
        self.assertEqual(response.status_code, 200)
        return response

    def confirm(self, response):
        form = response.context["confirm_form"]
        return self.client.post(self.CONFIRM_URL, form.initial, follow=True)

    def import_file(self, filename, content, fmt):
        response = self.upload(filename, content, fmt)
        self.assertIsNotNone(response.context.get("confirm_form"), self.errors(response))
        self.assertEqual(self.confirm(response).status_code, 200)

    def errors(self, response):
        result = response.context.get("result")
        if result is None:
            return response.content.decode()[:2000]
        return [str(e.error) for e in result.base_errors] + [
            f"{line}: {errs}" for line, errs in result.invalid_rows and
            [(r.number, r.error_dict) for r in result.invalid_rows] or []
        ]

    CSV = (
        "title,description,target_structure,expected_output,level,difficulty,categories,xp,is_active\n"
        'Papka,Papka yarating,"{""a/"": {}}",,1,easy,"Fayllar,Matn",5,1\n'
        'Grep,Xatolarni sanang,{},12,2,medium,Matn,10,1\n'
    )

    def test_csv(self):
        self.import_file("t.csv", self.CSV.encode(), "CSV")
        task = TaskTemplate.objects.get(title="Papka")
        self.assertEqual(task.target_structure, {"a/": {}})
        self.assertEqual(sorted(c.name for c in task.categories.all()), ["Fayllar", "Matn"])
        grep = TaskTemplate.objects.get(title="Grep")
        self.assertEqual((grep.expected_output, grep.level, grep.xp), ("12", 2, 10))

    def test_reimport_updates_by_title(self):
        self.import_file("t.csv", self.CSV.encode(), "CSV")
        self.import_file("t.csv", self.CSV.replace(",5,1\n", ",7,1\n").encode(), "CSV")
        self.assertEqual(TaskTemplate.objects.count(), 2)
        self.assertEqual(TaskTemplate.objects.get(title="Papka").xp, 7)

    def test_xlsx(self):
        import io
        import openpyxl
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.append(["title", "description", "target_structure", "level", "categories", "xp"])
        sheet.append(["Excel", "Fayl yarating", '{"a.txt": "salom"}', 1, "Fayllar", 4])
        buffer = io.BytesIO()
        book.save(buffer)
        self.import_file("t.xlsx", buffer.getvalue(), "XLSX")
        task = TaskTemplate.objects.get(title="Excel")
        self.assertEqual((task.target_structure, task.xp), ({"a.txt": "salom"}, 4))

    def test_json(self):
        import json
        data = [{"title": "Json", "description": "D", "target_structure": {"x/": {"y": None}},
                 "level": 1, "categories": "Matn", "xp": 3}]
        self.import_file("t.json", json.dumps(data).encode(), "JSON")
        self.assertEqual(TaskTemplate.objects.get(title="Json").target_structure, {"x/": {"y": None}})

    def test_export_roundtrip(self):
        self.import_file("t.csv", self.CSV.encode(), "CSV")
        from apps.task.resource import TaskResource
        exported = TaskResource().export().csv
        TaskTemplate.objects.all().delete()
        self.import_file("t.csv", exported.encode(), "CSV")
        self.assertEqual(TaskTemplate.objects.get(title="Papka").target_structure, {"a/": {}})

    def test_id_column_cannot_overwrite_other_row(self):
        self.import_file("t.csv", self.CSV.encode(), "CSV")
        grep_id = TaskTemplate.objects.get(title="Grep").id
        csv = f"id,title,description,target_structure,level,xp\n{grep_id},Boshqa,D,{{}},1,1\n"
        self.import_file("t.csv", csv.encode(), "CSV")
        self.assertEqual(TaskTemplate.objects.get(id=grep_id).title, "Grep")
        self.assertTrue(TaskTemplate.objects.filter(title="Boshqa").exists())

    def test_bad_rows_are_rejected(self):
        cases = [
            "title,description,target_structure,level,xp\nX,D,{buzuq json,1,1\n",
            'title,description,target_structure,level,xp\nX,D,"[1, 2]",1,1\n',
            'title,description,target_structure,level,xp\nX,D,"{""a"": 5}",1,1\n',
            "title,description,target_structure,level,xp\nX,D,{},0,1\n",
            "title,description,target_structure,level,xp,categories\nX,D,{},1,1,Yoq\n",
        ]
        for csv in cases:
            with self.subTest(csv=csv):
                response = self.upload("t.csv", csv.encode(), "CSV")
                self.assertIsNone(response.context.get("confirm_form"))
                self.assertFalse(TaskTemplate.objects.filter(title="X").exists())


class TemplateValidationTests(TestCase):
    def test_seed_templates_are_valid(self):
        call_command("seed_tasks", verbosity=0)
        for template in TaskTemplate.objects.all():
            template.full_clean()
