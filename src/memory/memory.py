""" Defines main class interface for reading and writing memory """

import json
import os
from typing import Any, Optional

from .models import ExpDoc, ExpTypes

class Memory:
    """ Provides interface for referencing context related to experiences """

    PARSER_VERSION = "0.0.1"

    def __init__(self, root_dir: str):

        # helper functions
        self.get_file_graph_key = lambda x: os.path.basename(os.path.dirname(x))
        self.get_dir_graph_key = lambda x: os.path.basename(x)

        # reserved names
        dir_exceptions = set(["assets"])
        self.not_reserved_dir = lambda x: x.is_dir() and x.name not in dir_exceptions

        file_exceptions = set(["links.json", "meta.json", "profile.json", "skills.json"])
        self.not_reserved_file = lambda x: x.is_file() and x.name not in file_exceptions

        # stores files that are purely containers
        self.containers = set() 
        self.check_container = lambda x: x not in self.containers

        # dual adjacency list allowing directional parent-child lookups in O(1)
        self.docs = {} # exp id is key (folder name) and ExpDoc is element
        self.parent_graph = {} # parent is key and children are elements
        self.child_graph = {} # child is key and parents is element
        self.type_graph = {} # type is key and elements are exps of that type

        # dict indicating all the special file info
        self.reserved_file_info = {}

        # load files for graph
        self.__load_graph(root_dir)

    def __parse_special_file(self, file) -> dict:
        # parses all special files

        with open(file.path, "r", encoding="utf-8") as f:
            self.reserved_file_info[file.name] = json.load(f)

    def __load_root_graph(self, root_dir: str) -> list[tuple]:
        # parses the root for special files

        exp_dirs: list = []

        for i in os.scandir("experiences"):

            if i.is_dir():
                exp_dirs.append(("dir", i.path, None))
            elif not self.not_reserved_file(i):
                # is reserved file
                self.__parse_special_file(i)

        return exp_dirs

    def __load_graph(self, root_dir: str) -> dict:
        # loads the full graph

        stack = self.__load_root_graph(root_dir)
        while len(stack) > 0:

            type, path, parent = stack.pop()

            if type == "dir":

                is_category: bool = True
                for i in os.scandir(path):

                    if i.is_dir() and self.not_reserved_dir(i):
                        stack.append(("dir", i.path, path))
                    elif i.is_file() and self.not_reserved_file(i):
                        stack.append(("file", i.path, parent))
                        is_category = False

                if is_category:
                    self.containers.add(path)

            elif type == "file":
                # adds file to graph

                parent_key = self.get_dir_graph_key(parent)
                if parent_key not in self.parent_graph:
                    self.parent_graph[parent_key] = []

                child_key = self.get_file_graph_key(path)
                self.child_graph[child_key] = parent_key

                with open(path, "r", encoding="utf-8") as file:
                    doc = ExpDoc(child_key, file.read())

                self.docs[child_key] = doc

                if doc.metadata.type not in self.type_graph:
                    self.type_graph[doc.metadata.type] = []

                self.type_graph[doc.metadata.type].append(child_key)
                self.parent_graph[parent_key].append(child_key)

    def get_reserved(self, alias: str) -> dict:
        """ Returns data in special file associated with alias """

        alias = f"{alias}.json"
        if alias in self.reserved_file_info:
            return self.reserved_file_info[alias]

        raise Exception(f"Special file '{alias}' not found in root of experiences directory")

    def get_exp(self, id: str) -> ExpDoc:

        if id in self.docs:
            return self.docs[id]
        
        raise Exception(f"Experience (id: {id}) not found")

    def get_category(self, category: ExpTypes) -> list[ExpDoc]:
        """ Gets the experiences associated with a specific category """

        return [self.docs[doc_id] for doc_id in self.type_graph[category] if doc_id in self.docs]

    def get_parent(self, child_id: str) -> Optional[ExpDoc]:
        """ Gets the parent of the experience """

        if (par := self.child_graph[child_id]) in self.docs.keys():
            return self.docs[par]

        return None

    def get_children(self, parent_id: str) -> list[ExpDoc]:
        """ Gets the children of the experience """

        if parent_id in self.parent_graph:
            return [self.docs[doc_id] for doc_id in self.parent_graph[parent_id] if doc_id in self.docs]

        return []
    