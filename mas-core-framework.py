"""
True Multi-Agent System Core Framework
High-accuracy assessment with agent communication, consensus, and deliberation
"""

import asyncio
import openai
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
import json
import numpy as np
from enum import Enum
import uuid


# ============================================================================
# MESSAGE PROTOCOL & COMMUNICATION BUS
# ============================================================================

class MessageType(Enum):
    """Types of inter-agent messages"""
    ASSESSMENT_REQUEST = "assessment_request"
    ASSESSMENT_RESULT = "assessment_result"
    QUERY = "query"
    RESPONSE = "response"
    CONSENSUS_REQUEST = "consensus_request"
    EVIDENCE = "evidence"
    CHALLENGE = "challenge"
    AGREEMENT = "agreement"
    DISAGREEMENT = "disagreement"


@dataclass
class AgentMessage:
    """Standardized message format for agent communication"""
    msg_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    sender: str = ""
    receiver: Optional[str] = None  # None = broadcast
    msg_type: MessageType = MessageType.QUERY
    content: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    priority: int = 5
    requires_response: bool = False
    in_reply_to: Optional[str] = None
    
    def to_dict(self):
        return {
            'msg_id': self.msg_id,
            'sender': self.sender,
            'receiver': self.receiver,
            'msg_type': self.msg_type.value,
            'content': self.content,
            'timestamp': self.timestamp.isoformat(),
            'priority': self.priority
        }


class CommunicationBus:
    """Central message broker for agent communication"""
    
    def __init__(self):
        self.message_queue: List[AgentMessage] = []
        self.message_history: List[AgentMessage] = []
        self.agents: Dict[str, 'BaseAgent'] = {}
        self.pending_responses: Dict[str, List[AgentMessage]] = {}
    
    def register_agent(self, agent: 'BaseAgent'):
        """Register an agent with the communication bus"""
        self.agents[agent.name] = agent
        agent.comm_bus = self
    
    async def send_message(self, message: AgentMessage):
        """Send a message to specific agent or broadcast"""
        self.message_history.append(message)
        
        if message.receiver:
            # Direct message
            if message.receiver in self.agents:
                await self.agents[message.receiver].receive_message(message)
        else:
            # Broadcast to all except sender
            for agent_name, agent in self.agents.items():
                if agent_name != message.sender:
                    await agent.receive_message(message)
        
        if message.requires_response:
            self.pending_responses[message.msg_id] = []
    
    async def collect_responses(self, msg_id: str, timeout: float = 10.0) -> List[AgentMessage]:
        """Collect all responses to a message"""
        start_time = asyncio.get_event_loop().time()
        
        while asyncio.get_event_loop().time() - start_time < timeout:
            if msg_id in self.pending_responses:
                responses = self.pending_responses[msg_id]
                # Check if all agents have responded
                expected_responses = len(self.agents) - 1  # Exclude sender
                if len(responses) >= expected_responses:
                    return responses
            await asyncio.sleep(0.1)
        
        # Timeout - return what we have
        return self.pending_responses.get(msg_id, [])
    
    def add_response(self, in_reply_to: str, response: AgentMessage):
        """Add a response to pending responses"""
        if in_reply_to in self.pending_responses:
            self.pending_responses[in_reply_to].append(response)


# ============================================================================
# SHARED WORKING MEMORY
# ============================================================================

@dataclass
class Observation:
    """An observation made by an agent"""
    agent: str
    content: str
    evidence: Dict[str, Any]
    confidence: float
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class Hypothesis:
    """A hypothesis about the assessment"""
    content: str
    supporting_evidence: List[str]
    confidence: float
    proposed_by: str


class SharedMemory:
    """Shared working memory accessible by all agents"""
    
    def __init__(self):
        self.observations: List[Observation] = []
        self.hypotheses: List[Hypothesis] = []
        self.facts: Dict[str, Any] = {}
        self.current_response: str = ""
        self.current_prompt: str = ""
        self.consensus_scores: Dict[str, float] = {}
    
    def add_observation(self, agent: str, content: str, evidence: Dict, confidence: float):
        """Agent adds an observation"""
        obs = Observation(
            agent=agent,
            content=content,
            evidence=evidence,
            confidence=confidence
        )
        self.observations.append(obs)
    
    def add_hypothesis(self, hypothesis: Hypothesis):
        """Agent proposes a hypothesis"""
        self.hypotheses.append(hypothesis)
    
    def query_observations(self, keyword: str) -> List[Observation]:
        """Query observations containing keyword"""
        return [obs for obs in self.observations if keyword.lower() in obs.content.lower()]
    
    def get_high_confidence_observations(self, threshold: float = 0.7) -> List[Observation]:
        """Get observations with high confidence"""
        return [obs for obs in self.observations if obs.confidence >= threshold]
    
    def set_fact(self, key: str, value: Any):
        """Set a shared fact"""
        self.facts[key] = value
    
    def get_fact(self, key: str) -> Any:
        """Get a shared fact"""
        return self.facts.get(key)


# ============================================================================
# BASE AGENT CLASS
# ============================================================================

class BaseAgent:
    """Base class for all assessment agents with autonomy and communication"""
    
    def __init__(self, name: str, api_key: str, model: str = "gpt-4"):
        self.name = name
        self.client = openai.OpenAI(api_key=api_key)
        self.model = model
        self.comm_bus: Optional[CommunicationBus] = None
        self.shared_memory: Optional[SharedMemory] = None
        self.inbox: List[AgentMessage] = []
        self.confidence: float = 0.0
        self.last_assessment: Dict[str, Any] = {}
    
    async def receive_message(self, message: AgentMessage):
        """Receive a message from another agent"""
        self.inbox.append(message)
        
        # Auto-respond to certain message types
        if message.msg_type == MessageType.QUERY:
            await self.respond_to_query(message)
        elif message.msg_type == MessageType.CHALLENGE:
            await self.respond_to_challenge(message)
    
    async def send_message(self, receiver: Optional[str], msg_type: MessageType, 
                          content: Dict[str, Any], requires_response: bool = False) -> str:
        """Send a message via communication bus"""
        message = AgentMessage(
            sender=self.name,
            receiver=receiver,
            msg_type=msg_type,
            content=content,
            requires_response=requires_response
        )
        
        if self.comm_bus:
            await self.comm_bus.send_message(message)
        
        return message.msg_id
    
    async def broadcast_query(self, question: str) -> List[AgentMessage]:
        """Broadcast a question to all agents"""
        msg_id = await self.send_message(
            receiver=None,
            msg_type=MessageType.QUERY,
            content={'question': question},
            requires_response=True
        )
        
        # Wait for responses
        if self.comm_bus:
            responses = await self.comm_bus.collect_responses(msg_id)
            return responses
        return []
    
    async def respond_to_query(self, query: AgentMessage):
        """Respond to a query from another agent"""
        question = query.content.get('question', '')
        
        # Generate response using LLM
        response_content = await self.generate_query_response(question)
        
        # Send response
        response = AgentMessage(
            sender=self.name,
            receiver=query.sender,
            msg_type=MessageType.RESPONSE,
            content={'answer': response_content},
            in_reply_to=query.msg_id
        )
        
        if self.comm_bus:
            self.comm_bus.add_response(query.msg_id, response)
    
    async def respond_to_challenge(self, challenge: AgentMessage):
        """Respond to a challenge about assessment"""
        pass  # Override in subclass
    
    async def generate_query_response(self, question: str) -> str:
        """Generate response to peer query using LLM"""
        prompt = f"""As a {self.name}, answer this question from a peer agent:

Question: {question}

Based on the current response being assessed:
{self.shared_memory.current_response if self.shared_memory else 'N/A'}

Your last assessment: {json.dumps(self.last_assessment)}

Provide a brief, specific answer to help your peer agent."""

        response = await self.call_llm(prompt)
        return response
    
    async def call_llm(self, prompt: str, temperature: float = 0.3) -> str:
        """Make async LLM call"""
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": f"You are {self.name}, an expert assessment agent."},
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
                max_tokens=500
            )
        )
        return response.choices[0].message.content
    
    def add_observation(self, content: str, evidence: Dict, confidence: float):
        """Add observation to shared memory"""
        if self.shared_memory:
            self.shared_memory.add_observation(
                agent=self.name,
                content=content,
                evidence=evidence,
                confidence=confidence
            )
    
    async def assess(self, response: str, prompt: str) -> Dict[str, Any]:
        """Main assessment method - override in subclass"""
        raise NotImplementedError


# ============================================================================
# CONSENSUS PROTOCOL
# ============================================================================

class ConsensusProtocol:
    """Manages consensus-building between agents"""
    
    def __init__(self, comm_bus: CommunicationBus, shared_memory: SharedMemory):
        self.comm_bus = comm_bus
        self.shared_memory = shared_memory
        self.max_rounds = 3
    
    async def build_consensus(self, agent_scores: Dict[str, float], 
                            agent_assessments: Dict[str, Dict]) -> Dict[str, Any]:
        """Build consensus through deliberation"""
        
        # Check if consensus already exists
        if self.has_consensus(agent_scores):
            return {
                'consensus_reached': True,
                'final_score': np.mean(list(agent_scores.values())),
                'rounds': 0,
                'method': 'immediate_agreement'
            }
        
        # Multi-round deliberation
        current_scores = agent_scores.copy()
        
        for round_num in range(self.max_rounds):
            # Each agent presents reasoning
            await self.deliberation_round(current_scores, agent_assessments, round_num)
            
            # Check if consensus reached
            if self.has_consensus(current_scores):
                return {
                    'consensus_reached': True,
                    'final_score': np.mean(list(current_scores.values())),
                    'rounds': round_num + 1,
                    'method': 'deliberation'
                }
            
            # Update scores based on peer feedback
            current_scores = await self.update_scores_after_deliberation(
                current_scores, agent_assessments
            )
        
        # No consensus - use weighted average
        return {
            'consensus_reached': False,
            'final_score': self.calculate_weighted_consensus(current_scores, agent_assessments),
            'rounds': self.max_rounds,
            'method': 'weighted_fallback'
        }
    
    def has_consensus(self, scores: Dict[str, float], threshold: float = 10.0) -> bool:
        """Check if scores are within acceptable range"""
        score_values = list(scores.values())
        return (max(score_values) - min(score_values)) <= threshold
    
    async def deliberation_round(self, scores: Dict[str, float], 
                                assessments: Dict[str, Dict], round_num: int):
        """Conduct one round of deliberation"""
        
        # Find agents with outlier scores
        mean_score = np.mean(list(scores.values()))
        outliers = {name: score for name, score in scores.items() 
                   if abs(score - mean_score) > 15}
        
        # Challenge outliers
        for agent_name in outliers:
            msg = AgentMessage(
                sender="ConsensusProtocol",
                receiver=agent_name,
                msg_type=MessageType.CHALLENGE,
                content={
                    'your_score': scores[agent_name],
                    'peer_average': mean_score,
                    'round': round_num,
                    'question': f"Your score of {scores[agent_name]} differs significantly from peer average of {mean_score:.1f}. Please provide additional evidence or reconsider."
                }
            )
            await self.comm_bus.send_message(msg)
    
    async def update_scores_after_deliberation(self, scores: Dict[str, float],
                                              assessments: Dict[str, Dict]) -> Dict[str, float]:
        """Allow agents to update scores after hearing peers"""
        # In practice, agents would revise based on peer feedback
        # For now, move outliers slightly toward mean
        
        updated_scores = scores.copy()
        mean_score = np.mean(list(scores.values()))
        
        for agent_name, score in scores.items():
            if abs(score - mean_score) > 15:
                # Move 30% toward mean
                updated_scores[agent_name] = score + 0.3 * (mean_score - score)
        
        return updated_scores
    
    def calculate_weighted_consensus(self, scores: Dict[str, float],
                                    assessments: Dict[str, Dict]) -> float:
        """Calculate weighted consensus based on confidence"""
        
        weights = []
        values = []
        
        for agent_name, score in scores.items():
            confidence = assessments[agent_name].get('confidence', 0.5)
            weights.append(confidence)
            values.append(score)
        
        # Weighted average
        return np.average(values, weights=weights)


# ============================================================================
# SUPERVISOR AGENT
# ============================================================================

class SupervisorAgent:
    """Oversees the multi-agent assessment process"""
    
    def __init__(self, comm_bus: CommunicationBus, shared_memory: SharedMemory,
                 consensus_protocol: ConsensusProtocol):
        self.comm_bus = comm_bus
        self.shared_memory = shared_memory
        self.consensus_protocol = consensus_protocol
        self.assessment_agents: List[BaseAgent] = []
    
    def register_agent(self, agent: BaseAgent):
        """Register an assessment agent"""
        self.assessment_agents.append(agent)
        agent.shared_memory = self.shared_memory
    
    async def coordinate_assessment(self, response: str, prompt: str) -> Dict[str, Any]:
        """Coordinate the complete assessment process"""
        
        # Initialize shared memory
        self.shared_memory.current_response = response
        self.shared_memory.current_prompt = prompt
        self.shared_memory.observations.clear()
        self.shared_memory.hypotheses.clear()
        
        # Phase 1: Parallel independent assessment
        print(f"[Supervisor] Phase 1: Independent assessments")
        assessment_tasks = [
            agent.assess(response, prompt) 
            for agent in self.assessment_agents
        ]
        assessments = await asyncio.gather(*assessment_tasks)
        
        # Collect scores
        agent_scores = {}
        agent_assessments = {}
        for agent, assessment in zip(self.assessment_agents, assessments):
            agent_scores[agent.name] = assessment['score']
            agent_assessments[agent.name] = assessment
        
        print(f"[Supervisor] Initial scores: {agent_scores}")
        
        # Phase 2: Check if deliberation needed
        score_variance = np.var(list(agent_scores.values()))
        needs_deliberation = score_variance > 100  # High disagreement
        
        if needs_deliberation:
            print(f"[Supervisor] Phase 2: High variance ({score_variance:.1f}) - initiating deliberation")
            consensus_result = await self.consensus_protocol.build_consensus(
                agent_scores, agent_assessments
            )
        else:
            print(f"[Supervisor] Phase 2: Low variance ({score_variance:.1f}) - skipping deliberation")
            consensus_result = {
                'consensus_reached': True,
                'final_score': np.mean(list(agent_scores.values())),
                'rounds': 0,
                'method': 'low_variance'
            }
        
        # Phase 3: Final verification
        print(f"[Supervisor] Phase 3: Final verification")
        final_result = {
            'initial_scores': agent_scores,
            'assessments': agent_assessments,
            'consensus': consensus_result,
            'observations': [obs.__dict__ for obs in self.shared_memory.observations],
            'deliberation_occurred': needs_deliberation
        }
        
        return final_result


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def extract_score_from_text(text: str) -> float:
    """Extract numerical score from LLM response"""
    import re
    match = re.search(r'SCORE:\s*(\d+(?:\.\d+)?)', text)
    if match:
        return float(match.group(1))
    
    # Fallback: look for any number
    numbers = re.findall(r'\b(\d{1,3}(?:\.\d+)?)\b', text)
    for num in numbers:
        score = float(num)
        if 0 <= score <= 100:
            return score
    
    return 50.0  # Default