"""Bounded parsers and static checks for local GraphQL/WebSocket fixtures."""

from typing import Any

from graphql import (
    GraphQLError,
    build_ast_schema,
    parse,
    print_ast,
)
from graphql.language import (
    EnumTypeDefinitionNode,
    InputObjectTypeDefinitionNode,
    InterfaceTypeDefinitionNode,
    ObjectTypeDefinitionNode,
    ScalarTypeDefinitionNode,
    UnionTypeDefinitionNode,
)
from graphql.language.ast import DocumentNode

from app.core.sanitization import sanitize_mapping
from app.models.synthetic_inventory import InventoryDocumentFormat
from app.schemas.protocol_inventory import ProtocolFixtureDocument
from app.services.inventory_parsers import InvalidInventoryDocument, load_local_document

MAX_GRAPHQL_TYPES = 200
MAX_GRAPHQL_FIELDS = 2_000
MAX_GRAPHQL_ARGUMENTS = 2_000
MAX_GRAPHQL_NAME_LENGTH = 120
MAX_GRAPHQL_TYPE_LENGTH = 300
_TYPE_NODES = (
    ObjectTypeDefinitionNode,
    InterfaceTypeDefinitionNode,
    InputObjectTypeDefinitionNode,
    EnumTypeDefinitionNode,
    ScalarTypeDefinitionNode,
    UnionTypeDefinitionNode,
)
_SDL_DEFINITION_KINDS = {
    "schema_definition",
    "scalar_type_definition",
    "object_type_definition",
    "interface_type_definition",
    "union_type_definition",
    "enum_type_definition",
    "input_object_type_definition",
    "directive_definition",
}


def _named_type(type_node: Any) -> str:
    return print_ast(type_node)


def _type_inventory(document: DocumentNode) -> tuple[list[dict[str, Any]], int]:
    definitions = [node for node in document.definitions if isinstance(node, _TYPE_NODES)]
    if not definitions or len(definitions) > MAX_GRAPHQL_TYPES:
        raise InvalidInventoryDocument(
            "GraphQL type count is missing or exceeds the supported limit."
        )

    types: list[dict[str, Any]] = []
    field_count = 0
    argument_count = 0
    for definition in definitions:
        type_name = definition.name.value
        if len(type_name) > MAX_GRAPHQL_NAME_LENGTH:
            raise InvalidInventoryDocument("GraphQL type names exceed the supported length.")
        fields: list[dict[str, Any]] = []
        if isinstance(definition, (ObjectTypeDefinitionNode, InterfaceTypeDefinitionNode)):
            field_nodes = definition.fields or []
        elif isinstance(definition, InputObjectTypeDefinitionNode):
            field_nodes = definition.fields or []
        else:
            field_nodes = []
        if field_nodes:
            for field in field_nodes:
                field_name = field.name.value
                field_type = _named_type(field.type)
                if (
                    len(field_name) > MAX_GRAPHQL_NAME_LENGTH
                    or len(field_type) > MAX_GRAPHQL_TYPE_LENGTH
                ):
                    raise InvalidInventoryDocument(
                        "GraphQL field metadata exceeds the supported length."
                    )
                arguments = [
                    {"name": argument.name.value, "type": _named_type(argument.type)}
                    for argument in (getattr(field, "arguments", None) or [])
                ]
                if any(
                    len(argument["name"]) > MAX_GRAPHQL_NAME_LENGTH
                    or len(argument["type"]) > MAX_GRAPHQL_TYPE_LENGTH
                    for argument in arguments
                ):
                    raise InvalidInventoryDocument(
                        "GraphQL argument metadata exceeds the supported length."
                    )
                argument_count += len(arguments)
                if argument_count > MAX_GRAPHQL_ARGUMENTS:
                    raise InvalidInventoryDocument(
                        "GraphQL argument count exceeds the supported limit."
                    )
                fields.append({"name": field_name, "type": field_type, "arguments": arguments})
        elif isinstance(definition, EnumTypeDefinitionNode):
            for value in definition.values or []:
                if len(value.name.value) > MAX_GRAPHQL_NAME_LENGTH:
                    raise InvalidInventoryDocument(
                        "GraphQL enum values exceed the supported length."
                    )
                fields.append({"name": value.name.value, "type": "enum", "arguments": []})
        elif isinstance(definition, UnionTypeDefinitionNode):
            for member in definition.types or []:
                if len(member.name.value) > MAX_GRAPHQL_NAME_LENGTH:
                    raise InvalidInventoryDocument(
                        "GraphQL union members exceed the supported length."
                    )
                fields.append({"name": member.name.value, "type": "member", "arguments": []})
        field_count += len(fields)
        if field_count > MAX_GRAPHQL_FIELDS:
            raise InvalidInventoryDocument("GraphQL field count exceeds the supported limit.")
        types.append(
            {
                "name": type_name,
                "kind": definition.kind.removesuffix("_type_definition"),
                "fields": fields,
            }
        )
    return types, field_count


def parse_protocol_fixture(
    document: str,
    document_format: InventoryDocumentFormat,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], int]:
    """Parse local SDL/endpoint metadata and return sanitized inventory and advisory results."""
    parsed = load_local_document(document, document_format)
    try:
        fixture = ProtocolFixtureDocument.model_validate(parsed)
        ast = parse(fixture.graphql_schema, max_tokens=50_000)
        if any(node.kind not in _SDL_DEFINITION_KINDS for node in ast.definitions):
            raise InvalidInventoryDocument(
                "GraphQL fixture must contain supported schema definitions only."
            )
        build_ast_schema(ast)
        types, field_count = _type_inventory(ast)
    except InvalidInventoryDocument:
        raise
    except (GraphQLError, ValueError, RecursionError, TypeError) as exc:
        raise InvalidInventoryDocument(
            "GraphQL schema is invalid or outside the supported subset."
        ) from exc

    endpoints = [endpoint.model_dump(mode="json") for endpoint in fixture.websocket_endpoints]
    findings: list[dict[str, Any]] = []
    for endpoint in endpoints:
        path = endpoint["path"]
        if endpoint["transport"] == "ws":
            findings.append(
                {
                    "rule_id": "websocket.cleartext_transport_declared",
                    "severity": "warning",
                    "title": "Fixture declares an unencrypted WebSocket transport",
                    "description": (
                        "The local fixture marks this endpoint as ws; this is a configuration "
                        "observation, not a live check."
                    ),
                    "evidence": {"path": path, "transport": "ws"},
                }
            )
        if endpoint["authentication"] == "not_declared":
            findings.append(
                {
                    "rule_id": "websocket.authentication_not_declared",
                    "severity": "info",
                    "title": "WebSocket authentication is not declared in the fixture",
                    "description": (
                        "The local fixture does not declare an authentication requirement; "
                        "runtime behavior was not tested."
                    ),
                    "evidence": {"path": path, "authentication": "not_declared"},
                }
            )
        if endpoint["origin_policy"] in ("wildcard", "not_declared"):
            findings.append(
                {
                    "rule_id": "websocket.origin_policy_needs_review",
                    "severity": "info",
                    "title": "WebSocket origin policy needs review",
                    "description": (
                        "The fixture declares a wildcard or unspecified origin policy; "
                        "no connection was attempted."
                    ),
                    "evidence": {"path": path, "origin_policy": endpoint["origin_policy"]},
                }
            )

    return types, endpoints, [sanitize_mapping(item) for item in findings], field_count
