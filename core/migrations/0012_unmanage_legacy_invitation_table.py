from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0011_userinvitation'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.DeleteModel(name='UserInvitation'),
            ],
        ),
    ]
