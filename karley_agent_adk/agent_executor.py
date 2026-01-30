import logging
from collections.abc import AsyncGenerator

from a2a.server.agent_execution import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import TaskState, UnsupportedOperationError
from a2a.utils.errors import ServerError

from google.adk import Runner
from google.adk.events import Event
from google.genai.types import Content, UserContent


from helpers.convertion_messages import (
    convert_a2a_parts_to_genai,
    convert_genai_parts_to_a2a
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)


class KarleyAgentExecutor(AgentExecutor):
    """An AgentExecutor that runs Karley's ADK-based Agent."""

    def __init__(self, runner: Runner):
        self.runner = runner
        self._running_sessions = {}

    def _run_agent(self, session_id, new_message: Content) -> AsyncGenerator[Event, None]:
        
        return self.runner.run_async(
            session_id=session_id, user_id="karley_agent", new_message=new_message
        )


    async def _process_request(self, new_message: Content, session_id: str, task_updater: TaskUpdater) -> None:
        print(f"DEBUG: Processando requisição para sessão: {session_id}")
        print(f"DEBUG: Mensagem recebida: {new_message}")
        
        session_obj = await self._upsert_session(session_id)
        session_id = session_obj.id

        async for event in self._run_agent(session_id, new_message):
            print(f"DEBUG: Evento recebido do ADK: {type(event)}")
            if event.is_final_response():
                parts = convert_genai_parts_to_a2a(
                    event.content.parts if event.content and event.content.parts else []
                )
                logger.debug("Yielding final response: %s", parts)
                print(f"DEBUG: RESPOSTA FINAL GERADA: {parts}")
                await task_updater.add_artifact(parts)
                await task_updater.complete()
                break
            if not event.get_function_calls():
                print(f"DEBUG: O agente Karley decidiu chamar uma ferramenta")
                logger.debug("Yielding update response")
                await task_updater.update_status(
                    TaskState.working,
                    message=task_updater.new_agent_message(
                        convert_genai_parts_to_a2a(
                            event.content.parts
                            if event.content and event.content.parts
                            else []
                        ),
                    ),
                )
            else:
                logger.debug("Skipping event")


    async def execute(self, context: RequestContext, event_queue: EventQueue):
        print(f"--- EXECUTE CHAMADO ---")
        print(f"Task ID: {context.task_id}")
        print(f"Context ID: {context.context_id}")
        
        if not context.task_id or not context.context_id:
            raise ValueError("RequestContext must have task_id and context_id")
        if not context.message:
            raise ValueError("RequestContext must have a message")

        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        if not context.current_task:
            updater.submit()
        updater.start_work()
        await self._process_request(
            UserContent(
                parts=convert_a2a_parts_to_genai(context.message.parts),
            ),
            context.context_id,
            updater,
        )


    async def cancel(self, context: RequestContext, event_queue: EventQueue):
        raise ServerError(error=UnsupportedOperationError())


    async def _upsert_session(self, session_id: str):
        session = await self.runner.session_service.get_session(
            app_name=self.runner.app_name, user_id="karley_agent", session_id=session_id
        )
        if session is None:
            session = await self.runner.session_service.create_session(
                app_name=self.runner.app_name,
                user_id="karley_agent",
                session_id=session_id,
            )
        if session is None:
            raise RuntimeError(f"Failed to get or create session: {session_id}")
        return session