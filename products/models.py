from django.db import models


class Category(models.Model):
    name_en = models.CharField(max_length=120, unique=True)
    name_ar = models.CharField(max_length=120, unique=True)
    icon = models.CharField(max_length=255, blank=True)
    is_restricted = models.BooleanField(default=False)

    class Meta:
        db_table = "categories"

    def __str__(self):
        return self.name_en
