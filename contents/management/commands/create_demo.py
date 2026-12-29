from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.crypto import get_random_string

from contents.models import Content
from contents.services import create_content, edit_content, start_watching
from users.models import User

OFFER = """\
Salary: 6000-8000 PLN
Place: Wroclaw, office
Start: 1 March
We are looking for a person who knows Python and Django."""

ARTICLE = """\
Never save passwords as plain text.
Django saves only a hash with a random salt."""

RULES = """\
The office is open from 8:00 to 18:00.
Dogs are welcome on Fridays."""


class Command(BaseCommand):
    help = (  # noqa: VNE003
        "Create an admin, an author and a reader who missed a few changes"
    )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        if User.objects.filter(email="reader@example.com").exists():
            raise CommandError("The demo data has already been created.")

        password = get_random_string(12)
        User.objects.create_superuser("admin@example.com", password)
        author = User.objects.create_user(
            "author@example.com",
            password,
            first_name="Adam",
            last_name="Lis",
        )
        reader = User.objects.create_user(
            "reader@example.com",
            password,
            first_name="Anna",
            last_name="Nowak",
        )
        offer, article, rules = (
            create_content(author, kind=kind, title=title, body=body)
            for kind, title, body in (
                (Content.Kind.OFFER, "Junior Python Developer", OFFER),
                (Content.Kind.ARTICLE, "How to store passwords", ARTICLE),
                (Content.Kind.DOCUMENT, "Office rules", RULES),
            )
        )

        for content in (offer, article, rules):
            start_watching(reader, content)

        body = OFFER.replace("6000-8000", "7000-9000")
        edit_content(offer.pk, author, body=body)
        body = body.replace("Wroclaw, office", "remote")
        edit_content(offer.pk, author, body=body)
        edit_content(offer.pk, author, title="Python Developer")
        edit_content(
            article.pk, author, body=f"{ARTICLE}\nUse a password manager."
        )

        self.stdout.write(
            "Accounts: admin@example.com, author@example.com, "
            "reader@example.com\n"
            f"Password for all of them: {password}\n"
            "The reader watches 3 contents and has not seen "
            "3 changes in the offer and 1 in the article."
        )
