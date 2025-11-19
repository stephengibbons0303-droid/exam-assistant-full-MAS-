"""
Specialized Assessment Agents for Multi-Agent System
Each agent has autonomy, can communicate, and participates in consensus
"""

from multi_agent_core import BaseAgent, MessageType, extract_score_from_text
import asyncio
import re
from typing import Dict, Any, List


class LanguageControlAgent(BaseAgent):
    """Autonomous agent for assessing grammar and language control"""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        super().__init__("LanguageControl", api_key, model)
        self.specialty = "grammar, syntax, and language accuracy"
    
    async def assess(self, response: str, prompt: str) -> Dict[str, Any]:
        """Assess language control with peer consultation if uncertain"""
        
        # Initial independent assessment
        initial_assessment = await self._perform_initial_assessment(response)
        
        self.last_assessment = initial_assessment
        self.confidence = initial_assessment['confidence']
        
        # If low confidence, consult peers
        if self.confidence < 0.6:
            peer_insights = await self._consult_peers(response)
            # Adjust assessment based on peer input
            initial_assessment = await self._refine_with_peer_input(
                initial_assessment, peer_insights
            )
        
        # Add observation to shared memory
        self.add_observation(
            content=f"Grammar assessment: {initial_assessment['summary']}",
            evidence={'error_count': initial_assessment.get('error_count', 0)},
            confidence=self.confidence
        )
        
        return initial_assessment
    
    async def _perform_initial_assessment(self, response: str) -> Dict[str, Any]:
        """Perform initial language control assessment"""
        
        prompt = f"""As an expert in language control assessment for CEFR A2/B1 learners, analyze this response:

Response: "{response}"

Assess:
1. Grammar accuracy (verb tenses, subject-verb agreement, articles)
2. Sentence structure variety and correctness
3. Word order
4. Basic vs complex errors

Provide:
- SCORE: [0-100]
- CONFIDENCE: [0.0-1.0] (how certain you are)
- ERROR_COUNT: [number of significant errors]
- SUMMARY: [2-3 sentence assessment]
- KEY_ISSUES: [list main problems if any]

Format exactly as shown."""

        llm_response = await self.call_llm(prompt)
        
        # Parse response
        score = extract_score_from_text(llm_response)
        
        confidence_match = re.search(r'CONFIDENCE:\s*(0?\.\d+|1\.0)', llm_response)
        confidence = float(confidence_match.group(1)) if confidence_match else 0.7
        
        error_match = re.search(r'ERROR_COUNT:\s*(\d+)', llm_response)
        error_count = int(error_match.group(1)) if error_match else 0
        
        summary_match = re.search(r'SUMMARY:\s*(.+?)(?=KEY_ISSUES:|$)', llm_response, re.DOTALL)
        summary = summary_match.group(1).strip() if summary_match else "Assessment completed"
        
        return {
            'score': score,
            'confidence': confidence,
            'error_count': error_count,
            'summary': summary,
            'raw_response': llm_response
        }
    
    async def _consult_peers(self, response: str) -> List[str]:
        """Ask peer agents for insights when uncertain"""
        
        question = f"I'm assessing grammar/language control and have low confidence. Do you see patterns in this response that might affect language assessment?"
        
        responses = await self.broadcast_query(question)
        
        return [resp.content.get('answer', '') for resp in responses]
    
    async def _refine_with_peer_input(self, initial: Dict, peer_insights: List[str]) -> Dict:
        """Refine assessment based on peer feedback"""
        
        if not peer_insights:
            return initial
        
        # Use LLM to integrate peer insights
        prompt = f"""You initially assessed language control with:
Score: {initial['score']}
Confidence: {initial['confidence']}

Your peer agents provided these insights:
{chr(10).join([f'- {insight}' for insight in peer_insights])}

Should you adjust your assessment? If yes, provide:
- ADJUSTED_SCORE: [0-100]
- ADJUSTED_CONFIDENCE: [0.0-1.0]
- REASONING: [why you adjusted or didn't]

If no adjustment needed, return original score with increased confidence."""

        llm_response = await self.call_llm(prompt)
        
        adjusted_score = extract_score_from_text(llm_response)
        
        conf_match = re.search(r'ADJUSTED_CONFIDENCE:\s*(0?\.\d+|1\.0)', llm_response)
        adjusted_conf = float(conf_match.group(1)) if conf_match else initial['confidence']
        
        return {
            'score': adjusted_score,
            'confidence': adjusted_conf,
            'error_count': initial['error_count'],
            'summary': initial['summary'] + " (refined with peer input)",
            'raw_response': llm_response,
            'peer_consultation': True
        }
    
    async def respond_to_challenge(self, challenge):
        """Respond when another agent challenges the score"""
        
        your_score = challenge.content['your_score']
        peer_average = challenge.content['peer_average']
        
        # Reconsider assessment
        prompt = f"""You scored language control at {your_score}, but peer agents averaged {peer_average:.1f}.

Original response: {self.shared_memory.current_response}

Your original assessment: {self.last_assessment['summary']}

Reconsider:
1. Did you miss or overweight something?
2. Are there mitigating factors?
3. Should you adjust your score?

Provide:
- REVISED_SCORE: [0-100] or MAINTAIN if no change
- EVIDENCE: [specific examples supporting your position]"""

        response = await self.call_llm(prompt)
        
        # Send evidence to supervisor
        await self.send_message(
            receiver="Supervisor",
            msg_type=MessageType.EVIDENCE,
            content={'response': response}
        )


class CoherenceAgent(BaseAgent):
    """Autonomous agent for assessing coherence and cohesion"""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        super().__init__("Coherence", api_key, model)
        self.specialty = "logical flow, cohesion, and organization"
    
    async def assess(self, response: str, prompt: str) -> Dict[str, Any]:
        """Assess coherence with autonomous reasoning"""
        
        # Check shared memory for relevant observations
        grammar_obs = self.shared_memory.query_observations("grammar")
        
        # Initial assessment
        assessment = await self._perform_assessment(response, grammar_obs)
        
        self.last_assessment = assessment
        self.confidence = assessment['confidence']
        
        # Add observation
        self.add_observation(
            content=f"Coherence: {assessment['summary']}",
            evidence={'linking_words': assessment.get('linking_words', [])},
            confidence=self.confidence
        )
        
        return assessment
    
    async def _perform_assessment(self, response: str, grammar_context: List) -> Dict:
        """Perform coherence assessment with context"""
        
        context_note = ""
        if grammar_context:
            context_note = f"\nNote: Grammar agent observed: {grammar_context[0].content if grammar_context else 'N/A'}"
        
        prompt = f"""Assess COHERENCE AND COHESION for A2/B1 level:

Response: "{response}"
{context_note}

Evaluate:
1. Logical flow of ideas
2. Use of linking words (transitions, connectors)
3. Topic consistency
4. Paragraph organization

Consider: Poor grammar might explain apparent coherence issues.

Provide:
- SCORE: [0-100]
- CONFIDENCE: [0.0-1.0]
- LINKING_WORDS: [list connectors found]
- SUMMARY: [brief assessment]"""

        llm_response = await self.call_llm(prompt)
        
        score = extract_score_from_text(llm_response)
        
        conf_match = re.search(r'CONFIDENCE:\s*(0?\.\d+|1\.0)', llm_response)
        confidence = float(conf_match.group(1)) if conf_match else 0.7
        
        linking_match = re.search(r'LINKING_WORDS:\s*\[(.+?)\]', llm_response)
        linking_words = linking_match.group(1).split(',') if linking_match else []
        
        summary_match = re.search(r'SUMMARY:\s*(.+?)$', llm_response, re.DOTALL)
        summary = summary_match.group(1).strip() if summary_match else ""
        
        return {
            'score': score,
            'confidence': confidence,
            'linking_words': [w.strip() for w in linking_words],
            'summary': summary,
            'raw_response': llm_response
        }


class LexicalResourceAgent(BaseAgent):
    """Autonomous agent for vocabulary assessment with DLI awareness"""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        super().__init__("LexicalResource", api_key, model)
        self.specialty = "vocabulary range, accuracy, and appropriateness"
        self.dli_items = []
        self.dli_mode = None
    
    def set_dli_context(self, dli_items: List[str], dli_mode: str):
        """Set DLI vocabulary context"""
        self.dli_items = dli_items
        self.dli_mode = dli_mode
    
    async def assess(self, response: str, prompt: str) -> Dict[str, Any]:
        """Assess vocabulary with DLI consideration"""
        
        # Base vocabulary assessment
        assessment = await self._assess_vocabulary(response)
        
        # DLI analysis if applicable
        if self.dli_items:
            dli_result = await self._assess_dli_usage(response)
            assessment['dli_analysis'] = dli_result
            
            # Apply DLI boost
            boost_per_item = 3 if self.dli_mode == "Closed DLI" else 2
            dli_boost = min(dli_result['correct_count'] * boost_per_item, 15)
            assessment['score'] = min(assessment['score'] + dli_boost, 100)
            assessment['dli_boost'] = dli_boost
        
        self.last_assessment = assessment
        self.confidence = assessment['confidence']
        
        # Share observation
        self.add_observation(
            content=f"Vocabulary: {assessment['summary']}",
            evidence={'variety_score': assessment.get('variety', 0)},
            confidence=self.confidence
        )
        
        return assessment
    
    async def _assess_vocabulary(self, response: str) -> Dict:
        """Assess base vocabulary quality"""
        
        prompt = f"""Assess LEXICAL RESOURCE for A2/B1:

Response: "{response}"

Evaluate:
1. Vocabulary range (variety vs repetition)
2. Word choice accuracy
3. Collocations
4. Level-appropriateness

Provide:
- SCORE: [0-100] (before any DLI adjustment)
- CONFIDENCE: [0.0-1.0]
- VARIETY: [1-10 scale]
- SUMMARY: [assessment]"""

        llm_response = await self.call_llm(prompt)
        
        score = extract_score_from_text(llm_response)
        
        conf_match = re.search(r'CONFIDENCE:\s*(0?\.\d+|1\.0)', llm_response)
        confidence = float(conf_match.group(1)) if conf_match else 0.7
        
        variety_match = re.search(r'VARIETY:\s*(\d+)', llm_response)
        variety = int(variety_match.group(1)) if variety_match else 5
        
        summary_match = re.search(r'SUMMARY:\s*(.+?)$', llm_response, re.DOTALL)
        summary = summary_match.group(1).strip() if summary_match else ""
        
        return {
            'score': score,
            'confidence': confidence,
            'variety': variety,
            'summary': summary,
            'raw_response': llm_response
        }
    
    async def _assess_dli_usage(self, response: str) -> Dict:
        """Assess DLI vocabulary usage"""
        
        response_lower = response.lower()
        correct_items = []
        
        for item in self.dli_items:
            if re.search(r'\b' + re.escape(item.lower()) + r'\b', response_lower):
                correct_items.append(item)
        
        return {
            'correct_items': correct_items,
            'correct_count': len(correct_items),
            'total_target': len(self.dli_items),
            'compliance_rate': len(correct_items) / len(self.dli_items) * 100 if self.dli_items else 0
        }


class TaskAchievementAgent(BaseAgent):
    """Autonomous agent for task completion assessment"""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        super().__init__("TaskAchievement", api_key, model)
        self.specialty = "prompt response, completeness, and relevance"
    
    async def assess(self, response: str, prompt: str) -> Dict[str, Any]:
        """Assess task achievement"""
        
        # Check if other agents found issues that affect task achievement
        all_obs = self.shared_memory.get_high_confidence_observations(0.7)
        
        assessment = await self._assess_task_completion(response, prompt, all_obs)
        
        self.last_assessment = assessment
        self.confidence = assessment['confidence']
        
        # Share critical observation
        self.add_observation(
            content=f"Task achievement: {assessment['summary']}",
            evidence={'prompt_addressed': assessment.get('prompt_addressed', False)},
            confidence=self.confidence
        )
        
        return assessment
    
    async def _assess_task_completion(self, response: str, prompt: str, 
                                     peer_observations: List) -> Dict:
        """Assess task achievement with peer context"""
        
        peer_context = ""
        if peer_observations:
            peer_context = "\n\nPeer agent observations:\n" + "\n".join([
                f"- {obs.agent}: {obs.content}" for obs in peer_observations[:3]
            ])
        
        assessment_prompt = f"""Assess TASK ACHIEVEMENT for A2/B1:

Prompt: "{prompt}"
Response: "{response}"
{peer_context}

Evaluate:
1. Does it answer the prompt?
2. Completeness
3. Relevance
4. Idea development
5. Length appropriateness

Provide:
- SCORE: [0-100]
- CONFIDENCE: [0.0-1.0]
- PROMPT_ADDRESSED: [true/false]
- SUMMARY: [assessment]"""

        llm_response = await self.call_llm(assessment_prompt)
        
        score = extract_score_from_text(llm_response)
        
        conf_match = re.search(r'CONFIDENCE:\s*(0?\.\d+|1\.0)', llm_response)
        confidence = float(conf_match.group(1)) if conf_match else 0.7
        
        addressed_match = re.search(r'PROMPT_ADDRESSED:\s*(true|false)', llm_response, re.IGNORECASE)
        prompt_addressed = addressed_match.group(1).lower() == 'true' if addressed_match else True
        
        summary_match = re.search(r'SUMMARY:\s*(.+?)$', llm_response, re.DOTALL)
        summary = summary_match.group(1).strip() if summary_match else ""
        
        return {
            'score': score,
            'confidence': confidence,
            'prompt_addressed': prompt_addressed,
            'summary': summary,
            'raw_response': llm_response
        }


class VerifierAgent(BaseAgent):
    """Meta-agent that verifies assessment quality and triggers consensus"""
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        super().__init__("Verifier", api_key, model)
        self.specialty = "assessment verification and anomaly detection"
    
    async def verify_assessments(self, agent_scores: Dict[str, float],
                                agent_assessments: Dict[str, Dict]) -> Dict:
        """Verify assessment quality - Option B+ verification"""
        
        response = self.shared_memory.current_response
        
        anomalies = []
        
        # 1. Score spread check
        scores = list(agent_scores.values())
        score_spread = max(scores) - min(scores)
        if score_spread > 25:
            anomalies.append(f"Large score spread: {score_spread:.1f} points")
        
        # 2. Individual outliers
        avg_score = np.mean(scores)
        for agent, score in agent_scores.items():
            if abs(score - avg_score) > 30:
                anomalies.append(f"{agent} score ({score}) differs significantly from average ({avg_score:.1f})")
        
        # 3. Response characteristics check
        word_count = len(response.split())
        if word_count < 30 and avg_score > 70:
            anomalies.append(f"High avg score ({avg_score:.1f}) for short response ({word_count} words)")
        elif word_count > 200 and avg_score < 40:
            anomalies.append(f"Low avg score ({avg_score:.1f}) for lengthy response ({word_count} words)")
        
        # 4. Confidence check
        low_confidence_agents = [
            agent for agent, assessment in agent_assessments.items()
            if assessment.get('confidence', 1.0) < 0.5
        ]
        if low_confidence_agents:
            anomalies.append(f"Low confidence from: {', '.join(low_confidence_agents)}")
        
        # If anomalies, perform independent verification
        needs_review = len(anomalies) > 0
        verifier_assessment = None
        
        if needs_review:
            verifier_assessment = await self._independent_verification(
                response, agent_scores, anomalies
            )
        
        return {
            'anomalies_detected': needs_review,
            'anomalies': anomalies,
            'verifier_assessment': verifier_assessment,
            'recommendation': 'consensus_needed' if needs_review else 'scores_acceptable'
        }
    
    async def _independent_verification(self, response: str, 
                                       agent_scores: Dict, anomalies: List) -> Dict:
        """Perform independent verification"""
        
        prompt = f"""As a verification agent, independently assess this A2/B1 response:

Response: "{response}"

Agent scores: {agent_scores}

Detected anomalies:
{chr(10).join(['- ' + a for a in anomalies])}

Provide independent assessment:
- FAIR_SCORE: [0-100]
- CONFIDENCE: [0.0-1.0]
- ANALYSIS: [Are the agent scores reasonable? What's a fair score?]"""

        llm_response = await self.call_llm(prompt)
        
        fair_score = extract_score_from_text(llm_response)
        
        conf_match = re.search(r'CONFIDENCE:\s*(0?\.\d+|1\.0)', llm_response)
        confidence = float(conf_match.group(1)) if conf_match else 0.7
        
        analysis_match = re.search(r'ANALYSIS:\s*(.+?)$', llm_response, re.DOTALL)
        analysis = analysis_match.group(1).strip() if analysis_match else ""
        
        return {
            'fair_score': fair_score,
            'confidence': confidence,
            'analysis': analysis,
            'raw_response': llm_response
        }


import numpy as np