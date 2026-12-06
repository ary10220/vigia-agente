"""Tests de límites: lista blanca y contador de herramientas.

Estos tests usan run_tool directamente para verificar que la lista
blanca y el límite funcionan correctamente.
"""

import pytest

from agent.tools import ROUTE_TOOLS, run_tool
from tests.agent.conftest import make_test_video


class TestWhitelist:
    """La lista blanca rechaza herramientas fuera de su ruta."""

    def test_analyze_only_allows_analyze_video(self, agent_ctx):
        """La ruta analyze solo permite analyze_video."""
        result = run_tool(agent_ctx, "analyze", "query_incidents", period="all")
        assert result.ok is False
        assert result.error.code == "tool_not_allowed"

    def test_history_only_allows_query_incidents(self, agent_ctx):
        """La ruta history solo permite query_incidents."""
        result = run_tool(agent_ctx, "history", "analyze_video",
                          upload_id="x", mode="peleas")
        assert result.ok is False
        assert result.error.code == "tool_not_allowed"

    def test_unknown_route(self, agent_ctx):
        """Ruta desconocida rechaza cualquier herramienta."""
        result = run_tool(agent_ctx, "unknown_route", "analyze_video",
                          upload_id="x", mode="peleas")
        assert result.ok is False
        assert result.error.code == "tool_not_allowed"


class TestToolLimit:
    """El límite de 4 llamadas por turno se respeta."""

    def test_fifth_call_rejected(self, agent_ctx):
        """La 5.ª llamada a herramientas se rechaza."""
        # Simular 4 llamadas exitosas
        agent_ctx.tool_calls = 4

        result = run_tool(agent_ctx, "history", "query_incidents", period="all")
        assert result.ok is False
        assert result.error.code == "tool_limit"

    def test_four_calls_ok(self, agent_ctx):
        """4 llamadas se ejecutan sin problemas."""
        for _ in range(4):
            result = run_tool(agent_ctx, "history", "query_incidents", period="all")
            assert result.ok is True
        assert agent_ctx.tool_calls == 4

        # La 5.ª falla
        result = run_tool(agent_ctx, "history", "query_incidents", period="all")
        assert result.ok is False
        assert result.error.code == "tool_limit"


class TestRouteToolsCompleteness:
    """Verifica que ROUTE_TOOLS cubre las rutas del diseño."""

    def test_all_routes_defined(self):
        """Las 5 rutas del diseño están en ROUTE_TOOLS."""
        expected = {"analyze", "model_info", "history", "register", "notify"}
        assert set(ROUTE_TOOLS.keys()) == expected

    def test_no_overlap(self):
        """Ninguna herramienta aparece en más de una ruta."""
        all_tools = []
        for tools in ROUTE_TOOLS.values():
            all_tools.extend(tools)
        assert len(all_tools) == len(set(all_tools))
