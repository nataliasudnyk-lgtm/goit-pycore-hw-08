# Filename: assistant_bot.py

from __future__ import annotations

from collections import UserDict
from datetime import datetime, date, timedelta
from pathlib import Path
import re
import pickle


# ----- Persistence (pickle) -----

def save_data(book, filename: Path) -> None:
    with open(filename, "wb") as f:
        pickle.dump(book, f)


def load_data(filename: Path):
    try:
        with open(filename, "rb") as f:
            return pickle.load(f)
    except FileNotFoundError:
        return AddressBook()
    except (pickle.UnpicklingError, EOFError):
        return AddressBook()


# ----- Fields (validation + formatting) -----

class Field:
    def __init__(self, value):
        self.value = value

    def __str__(self) -> str:
        return str(self.value)


class Name(Field):
    pass


class Phone(Field):
    # Exactly 10 digits (store digits only)
    def __init__(self, value: str):
        digits = re.sub(r"\D", "", str(value))
        if len(digits) != 10:
            raise ValueError("Phone must contain exactly 10 digits (example: 0501234567).")
        super().__init__(digits)


class Birthday(Field):
    # DD.MM.YYYY (store as datetime)
    def __init__(self, value: str):
        try:
            dt = datetime.strptime(str(value), "%d.%m.%Y")
        except ValueError:
            raise ValueError("Invalid date format. Use DD.MM.YYYY")
        super().__init__(dt)

    def __str__(self) -> str:
        return self.value.strftime("%d.%m.%Y")


# ----- Records -----

class Record:
    # One contact: name + phones + optional birthday
    def __init__(self, name: str):
        self.name = Name(name)
        self.phones: list[Phone] = []
        self.birthday: Birthday | None = None

    def add_phone(self, phone: str) -> None:
        self.phones.append(Phone(phone))

    def find_phone(self, phone: str) -> Phone | None:
        digits = re.sub(r"\D", "", str(phone))
        for p in self.phones:
            if p.value == digits:
                return p
        return None

    def remove_phone(self, phone: str) -> None:
        phone_obj = self.find_phone(phone)
        if phone_obj is None:
            raise ValueError("Phone not found for this contact.")
        self.phones.remove(phone_obj)

    def edit_phone(self, old_phone: str, new_phone: str) -> None:
        phone_obj = self.find_phone(old_phone)
        if phone_obj is None:
            raise ValueError("Old phone not found for this contact.")
        phone_obj.value = Phone(new_phone).value

    def add_birthday(self, birthday: str) -> None:
        self.birthday = Birthday(birthday)

    def __str__(self) -> str:
        phones_str = "; ".join(p.value for p in self.phones) if self.phones else "-"
        birthday_str = str(self.birthday) if self.birthday else "-"
        return f"Contact: {self.name.value} | Phones: {phones_str} | Birthday: {birthday_str}"


# ----- AddressBook -----

class AddressBook(UserDict):
    # Storage for records + birthday helper
    def add_record(self, record: Record) -> None:
        self.data[record.name.value] = record

    def find(self, name: str) -> Record | None:
        return self.data.get(name)

    def delete(self, name: str) -> None:
        if name not in self.data:
            raise ValueError("Contact not found.")
        del self.data[name]

    def get_upcoming_birthdays(self) -> list[dict]:
        # Next 7 days (shift weekend -> Monday)
        today = date.today()
        end_day = today + timedelta(days=6)
        result: list[dict] = []

        for record in self.data.values():
            if record.birthday is None:
                continue

            bdt: datetime = record.birthday.value
            bday = date(today.year, bdt.month, bdt.day)
            if bday < today:
                bday = date(today.year + 1, bdt.month, bdt.day)

            congr = bday
            if congr.weekday() == 5:
                congr += timedelta(days=2)
            elif congr.weekday() == 6:
                congr += timedelta(days=1)

            if today <= congr <= end_day:
                result.append(
                    {"name": record.name.value, "congratulation_date": congr.strftime("%d.%m.%Y")}
                )

        result.sort(key=lambda x: datetime.strptime(x["congratulation_date"], "%d.%m.%Y"))
        return result


# ----- CLI helpers -----

def normalize_command(user_input: str) -> str:
    # Support: add birthday / show birthday (with space)
    lower = user_input.lower().strip()

    if lower.startswith("add birthday "):
        return "add-birthday " + user_input.strip()[len("add birthday "):]
    if lower == "add birthday":
        return "add-birthday"

    if lower.startswith("show birthday "):
        return "show-birthday " + user_input.strip()[len("show birthday "):]
    if lower == "show birthday":
        return "show-birthday"

    return user_input.strip()


def parse_input(user_input: str):
    # Split into command + args
    user_input = user_input.strip()
    if not user_input:
        return "", []
    parts = user_input.split()
    return parts[0].lower(), parts[1:]


def input_error(func):
    # Convert exceptions to friendly messages
    def wrapper(args, book: AddressBook):
        try:
            return func(args, book)
        except IndexError:
            return "Not enough arguments. Type 'help'."
        except ValueError as e:
            return str(e)
        except TypeError:
            return "Invalid usage. Type 'help'."
    return wrapper


def help_text() -> str:
    # Short help + rules
    return (
        "Commands:\n"
        "  hello\n"
        "  add <name> <phone>\n"
        "  change <name> <old_phone> <new_phone>\n"
        "  phone <name>\n"
        "  all\n"
        "  add-birthday <name> <DD.MM.YYYY>   (or: add birthday ...)\n"
        "  show-birthday <name>              (or: show birthday ...)\n"
        "  birthdays\n"
        "  close | exit\n"
        "\n"
        "Rules:\n"
        "  phone: 10 digits\n"
        "  birthday: DD.MM.YYYY\n"
    )


# ----- Command handlers -----

@input_error
def add_contact(args, book: AddressBook):
    if len(args) < 2:
        return "Usage: add <name> <phone>"
    name, phone = args[0], args[1]

    record = book.find(name)
    if record is None:
        record = Record(name)
        book.add_record(record)
        record.add_phone(phone)
        return "Contact added."

    record.add_phone(phone)
    return "Contact updated (phone added)."


@input_error
def change_contact(args, book: AddressBook):
    if len(args) < 3:
        return "Usage: change <name> <old_phone> <new_phone>"
    name, old_phone, new_phone = args[0], args[1], args[2]

    record = book.find(name)
    if record is None:
        return "Contact not found."

    record.edit_phone(old_phone, new_phone)
    return "Phone updated."


@input_error
def show_phone(args, book: AddressBook):
    if len(args) < 1:
        return "Usage: phone <name>"
    name = args[0]

    record = book.find(name)
    if record is None:
        return "Contact not found."
    if not record.phones:
        return "No phone numbers for this contact."
    return "; ".join(p.value for p in record.phones)


@input_error
def show_all(args, book: AddressBook):
    if not book.data:
        return "Address book is empty."
    return "\n".join(str(record) for record in book.data.values())


@input_error
def add_birthday_cmd(args, book: AddressBook):
    if len(args) < 2:
        return "Usage: add-birthday <name> <DD.MM.YYYY>"
    name, birthday = args[0], args[1]

    record = book.find(name)
    if record is None:
        return "Contact not found."

    record.add_birthday(birthday)
    return "Birthday added."


@input_error
def show_birthday_cmd(args, book: AddressBook):
    if len(args) < 1:
        return "Usage: show-birthday <name>"
    name = args[0]

    record = book.find(name)
    if record is None:
        return "Contact not found."
    if record.birthday is None:
        return "Birthday is not set for this contact."
    return str(record.birthday)


@input_error
def birthdays_cmd(args, book: AddressBook):
    upcoming = book.get_upcoming_birthdays()
    if not upcoming:
        return "No upcoming birthdays in the next 7 days."
    return "\n".join(f"{i['congratulation_date']} - {i['name']}" for i in upcoming)


# ----- Main loop -----

def main():
    data_file = Path(__file__).with_name("addressbook.pkl")
    book = load_data(data_file)

    print("Welcome to the assistant bot!")
    print("Type 'help' to see commands.")

    try:
        while True:
            raw = input("Enter a command: ").strip()
            if not raw:
                continue

            user_input = normalize_command(raw)
            command, args = parse_input(user_input)

            if command in ("close", "exit"):
                print("Good bye!")
                save_data(book, data_file)
                break
            if command == "help":
                print(help_text())
                continue
            if command == "hello":
                print("How can I help you?")
                continue

            if command == "add":
                print(add_contact(args, book))
            elif command == "change":
                print(change_contact(args, book))
            elif command == "phone":
                print(show_phone(args, book))
            elif command == "all":
                print(show_all(args, book))
            elif command == "add-birthday":
                print(add_birthday_cmd(args, book))
            elif command == "show-birthday":
                print(show_birthday_cmd(args, book))
            elif command == "birthdays":
                print(birthdays_cmd(args, book))
            else:
                print("Invalid command. Type 'help'.")

    finally:
        save_data(book, data_file)


if __name__ == "__main__":
    main()