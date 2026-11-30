import hashlib
import json
import os
from io import StringIO

import yaml

import time
from socket import create_connection

from jinja2 import FileSystemLoader, PackageLoader, Environment, TemplateNotFound


def get_nonce(struct):
    cipher = hashlib.md5()

    if isinstance(struct, dict):
        struct = list(struct.items())

    if isinstance(struct, list):
        for x in sorted(struct):
            cipher.update(get_nonce(x).encode("utf8"))
    elif isinstance(struct, tuple):
        for x in struct:
            cipher.update(get_nonce(x).encode("utf8"))
    else:
        cipher.update(repr(struct).encode("utf8"))

    return cipher.hexdigest()


def wait_for_port(address, port=22):
    while True:
        try:
            create_connection((address, port), 5)
            return
        except Exception as e:
            print("Still waiting for %s:%s" % (address, port))
        time.sleep(5)


def wait_for_cloud_init(env):
    while True:
        res = env.run(
            "ls /var/lib/cloud/instance/ | grep boot-finished",
            hide=True,
            ignore_errors=True
        )
        if "No such file" in res["stderr"] or res["stdout"].strip():
            break
        print("Still waiting for cloud-init")
        time.sleep(5)


def render_template_simple(template_name, context):
    loader = FileSystemLoader(['.', '_stack'])
    j2_env = Environment(loader=loader)

    def to_json(input):
        return json.dumps(input)

    j2_env.filters["json"] = to_json
    try:
        j2_template = j2_env.get_template(template_name)
    except TemplateNotFound:
        loader = PackageLoader("deploy")
        j2_env = Environment(loader=loader)
        j2_env.filters["json"] = to_json
        j2_template = j2_env.get_template(template_name)
    return j2_template.render(**{
        **context,
        "hashlib": hashlib
    })


def render_template(template_name, context):
    loader = FileSystemLoader(['.', '_stack'])
    j2_env = Environment(loader=loader)
    def to_json(input):
        return json.dumps(input)
    j2_env.filters["json"] = to_json
    try:
        j2_template = j2_env.get_template(template_name)
    except TemplateNotFound:
        loader = PackageLoader("deploy")
        j2_env = Environment(loader=loader)
        j2_env.filters["json"] = to_json
        j2_template = j2_env.get_template(template_name)
    buf = StringIO(j2_template.render(**{
        **context,
        "hashlib": hashlib
    }))
    buf.name = template_name

    class Loader(yaml.SafeLoader):
        def __init__(self, stream):
            super(Loader, self).__init__(stream)

        def include(self, node):
            filename = self.construct_scalar(node).strip()
            result = {}
            filename = os.path.join("_stack/", filename)
            j2_template = j2_env.get_template(filename)
            buf = StringIO(j2_template.render(**context))
            buf.name = filename
            result.update(yaml.load(buf, Loader))
            return result

        def merge(self, node):
            bits = self.construct_sequence(node, True)
            result = {}
            for bit in bits:
                result.update(bit)
            return result

        def json(self, node):
            return json.dumps(self.construct_sequence(node, True))

    Loader.add_constructor('!include', Loader.include)
    Loader.add_constructor('!json', Loader.json)
    Loader.add_constructor('!merge', Loader.merge)
    data = yaml.load(buf, Loader)

    def postprocess_dict(d):
        if "<" in d:
            new_d = {}
            if type(d["<"]) is list:
                for x in d["<"]:
                    new_d.update(x)
            else:
                new_d.update(d["<"])
            del (d["<"])
            new_d.update(d)
            d = new_d

        for k in list(d.keys()):
            if type(k) is str and k != "<" and k.startswith("<"):
                new_d = {}
                if type(d[k]) is list:
                    for x in d[k]:
                        new_d.update(x)
                else:
                    new_d.update(d[k])
                del (d[k])
                new_d.update(d[k[1:]])
                d[k[1:]] = new_d

        for k in d:
            if type(d[k]) == dict:
                d[k] = postprocess_dict(d[k])

        return d
    return postprocess_dict(data)
