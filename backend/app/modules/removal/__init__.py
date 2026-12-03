"""Confirm-delete: shows what is attached to a department or role, then deletes it and deals with each thing.

It owns no table. It reads other modules' tables to list what is attached, and changes them only through those
modules' own actions, so permissions, audit entries and notifications behave as usual.
"""
