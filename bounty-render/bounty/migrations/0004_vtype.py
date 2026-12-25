from django.db import migrations

OLD = {"Boshqa": "Boşqa"}


def go(apps, schema):
    for a, b in OLD.items():
        apps.get_model("bounty", "Report").objects.filter(vtype=a).update(vtype=b)


class Migration(migrations.Migration):
    dependencies = [("bounty", "0003_yangi_alifbo")]
    operations = [migrations.RunPython(go, migrations.RunPython.noop)]
