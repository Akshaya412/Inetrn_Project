from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, TypedDict
from datetime import datetime
from langgraph.graph import StateGraph, END
import logging
import uuid

logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    """Base state for all agents."""
    user_id: str
    input: Dict[str, Any]
    output: Dict[str, Any]
    actions: List[Dict[str, Any]]
    errors: List[str]
    requires_approval: bool
    approved: Optional[bool]
    completed: bool


class BaseAgent(ABC):
    """Abstract base class for all AI agents with LangGraph state machine."""

    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
        self.graph = self._build_graph()

    @abstractmethod
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state machine for this agent."""
        pass

    def _create_action_record(
        self,
        action: str,
        input_data: Dict,
        requires_approval: bool = False,
    ) -> Dict:
        """Create a structured action record for logging and approval."""
        return {
            "id": str(uuid.uuid4()),
            "agent_name": self.name,
            "action": action,
            "input_data": input_data,
            "requires_approval": requires_approval,
            "created_at": datetime.utcnow().isoformat(),
            "status": "pending_approval" if requires_approval else "auto",
        }

    async def run(self, user_id: str, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the agent graph and return results."""
        initial_state: AgentState = {
            "user_id": user_id,
            "input": input_data,
            "output": {},
            "actions": [],
            "errors": [],
            "requires_approval": False,
            "approved": None,
            "completed": False,
        }

        try:
            app = self.graph.compile()
            final_state = await app.ainvoke(initial_state)
            logger.info(f"Agent {self.name} completed for user {user_id}")
            return final_state
        except Exception as e:
            logger.error(f"Agent {self.name} error: {e}", exc_info=True)
            return {**initial_state, "errors": [str(e)], "completed": False}

    def log_action(self, state: AgentState, action: str, data: dict) -> AgentState:
        """Append an action to state's action log."""
        record = self._create_action_record(action, data)
        return {**state, "actions": state["actions"] + [record]}
