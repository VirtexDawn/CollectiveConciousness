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


class Settings(BaseModel):
    sub_domain = CharField(index=True)
    key = CharField(index=True)
    value = TextField(null=True)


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
    key_name = CharField(unique=True, index=True)       # Cocok 1:1 dengan Units.key_name & nama folder
    name = CharField(unique=True, index=True)           # Canonical key_name
    unit_name = CharField(default='', index=True)       # Nama display Unit
    unit_id = IntegerField(null=True, index=True)       # UnitID dari tabel Units
    folder_path = CharField(default='')                 # Path direktori Assets/Portrait/<KeyName>
    primary_file = CharField(default='')                # Path file gambar utama (Portrait.jpg / dll)
    files = TextField(default='[]')                     # JSON list seluruh path gambar di folder tsb
    dir_signature = CharField(default='')               # SHA-256 signature (mtime_ns + size) isi folder
    attributes = TextField(default='{}')                # Metadata tambahan (file_map, file_count, dll)

class Maps(BaseModel):
    sub_domain = CharField(index=True)            # Category: 'Combat' / 'Exploration'
    key_name = CharField(default='', index=True)  # MapKey: mis. 'Starter'
    name = CharField(unique=True, index=True)     # TargetKey: mis. 'Combat/Starter'
    map_id = IntegerField(null=True, index=True)  # Numeric MapID: mis. 1000, 3000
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