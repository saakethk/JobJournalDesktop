""" Defines main class interface for reading and writing memory """

import re

# TODO: add ability for evolving memory

class Memory:

    def __init__(self, path: str):
        self.path = path