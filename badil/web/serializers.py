import re

from rest_framework import serializers

from badil import pharmacies
from badil.web.models import MAX_TITLE

MIN_PASSWORD = 8
MAX_NAME = 60
MAX_MESSAGE = 1000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_email(value: str) -> str:
    email = value.strip().lower()
    if not EMAIL_RE.match(email):
        raise serializers.ValidationError("Adresse e-mail invalide.")
    return email


def strong_password(value: str) -> str:
    if len(value) < MIN_PASSWORD:
        raise serializers.ValidationError(f"Le mot de passe doit contenir au moins {MIN_PASSWORD} caractères.")
    return value


class EmailOnly(serializers.Serializer):
    email = serializers.CharField(validators=[])

    def validate_email(self, value):
        return clean_email(value)


class Login(EmailOnly):
    password = serializers.CharField(trim_whitespace=False)


class Register(Login):
    name = serializers.CharField(max_length=MAX_NAME)

    def validate_password(self, value):
        return strong_password(value)


class Reset(Register):
    name = None
    code = serializers.CharField()


class Title(serializers.Serializer):
    title = serializers.CharField(max_length=MAX_TITLE)


class NewConversation(serializers.Serializer):
    title = serializers.CharField(max_length=MAX_TITLE, required=False, allow_null=True, allow_blank=True)


class Profile(serializers.Serializer):
    pregnant = serializers.BooleanField(default=False)
    breastfeeding = serializers.BooleanField(default=False)
    age_years = serializers.IntegerField(min_value=0, max_value=120, allow_null=True, default=None)
    allergies = serializers.ListField(child=serializers.CharField(), default=list)


class Location(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class NewMessage(serializers.Serializer):
    text = serializers.CharField(max_length=MAX_MESSAGE)
    profile = Profile(allow_null=True, default=None)
<<<<<<< HEAD
    location = Location(allow_null=True, default=None)
=======


class NearbyPlaces(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    kind = serializers.ChoiceField(choices=pharmacies.KINDS, required=False, allow_blank=True, default="")
    limit = serializers.IntegerField(min_value=1, max_value=pharmacies.MAX_LIMIT, default=pharmacies.DEFAULT_LIMIT)
    radius_km = serializers.FloatField(min_value=0.5, max_value=pharmacies.MAX_RADIUS_KM,
                                       default=pharmacies.DEFAULT_RADIUS_KM)
>>>>>>> 7b9787e21b7916f9af9cad57a8fb15416373718a
