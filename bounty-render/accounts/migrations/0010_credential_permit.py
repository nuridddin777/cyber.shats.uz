from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0009_yangi_alifbo")]
    operations = [migrations.AddField("credential", "permit", models.BooleanField(default=True, verbose_name="Mustaqil işlaş ruxsati"))]
