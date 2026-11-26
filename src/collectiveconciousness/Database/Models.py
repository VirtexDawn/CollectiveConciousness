from peewee import (
    Model,
    CharField,
    IntegerField,
    TextField,
)
from .Config import db


class BaseModel(Model):
    class Meta:
        database = db


class Units(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    unit_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')


class Weapons(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(index=True)
    ability_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')

    class Meta:
        indexes = (
            (('sub_domain', 'name'), True),
        )


class Traits(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    trait_id = IntegerField(null=True, index=True)
    description = TextField(default='')
    attributes = TextField(default='{}')


class Player(BaseModel):
    sub_domain = CharField(index=True)
    name = CharField(index=True)
    attributes = TextField(default='{}')

    class Meta:
        indexes = (
            (('sub_domain', 'name'), True),
        )


class Settings(BaseModel):
    sub_domain = CharField(index=True)
    key = CharField(index=True)
    value = TextField(null=True)

    class Meta:
        indexes = (
            (('sub_domain', 'key'), True),
        )


class Music(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    title = CharField(default='', index=True)
    source = CharField(default='')
    url = CharField(default='')
    attributes = TextField(default='{}')


class SFX(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    url = CharField(default='')
    attributes = TextField(default='{}')


class Portraits(BaseModel):
    sub_domain = CharField(default='Portrait', index=True)
    key_name = CharField(unique=True, index=True)
    name = CharField(unique=True, index=True)
    unit_name = CharField(default='', index=True)
    unit_id = IntegerField(null=True, index=True)
    folder_path = CharField(default='')
    primary_file = CharField(default='')
    files = TextField(default='[]')
    dir_signature = CharField(default='')
    attributes = TextField(default='{}')


class Maps(BaseModel):
    sub_domain = CharField(index=True)
    key_name = CharField(default='', index=True)
    name = CharField(unique=True, index=True)
    map_id = IntegerField(null=True, index=True)
    attributes = TextField(default='{}')


class SeederLog(BaseModel):
    domain_name = CharField(unique=True)
    content_hash = CharField(default='')


MODEL_REGISTRY = {
    'units': Units,
    'weapons': Weapons,
    'traits': Traits,
    'player': Player,
    'settings': Settings,
    'music': Music,
    'sfx': SFX,
    'portraits': Portraits,
    'maps': Maps,
    'seeder_log': SeederLog,
}