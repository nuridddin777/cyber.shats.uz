from django.db import migrations

LIST = [("OffSec (OSCP, OSWE, OSEP)", "offsec.com"), ("CompTIA (Security+, CySA+, PenTest+)", "comptia.org"), ("EC-Council (CEH, CPENT)", "eccouncil.org"),
        ("ISC2 (CISSP, SSCP)", "isc2.org"), ("ISACA (CISA, CISM)", "isaca.org"), ("GIAC (GSEC, GPEN, GWAPT)", "giac.org"), ("Cisco (CCNA, CyberOps)", "cisco.com"), ("CREST", "crest-approved.org")]


def add(apps, schema):
    Issuer = apps.get_model("accounts", "Issuer")
    for name, place in LIST:
        Issuer.objects.get_or_create(name=name, defaults={"kind": "x", "place": place})


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_credential")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
