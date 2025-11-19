"""
Multi-Agent System Processor for Streamlit Integration
Handles batch processing with true multi-agent coordination
"""

import asyncio
import pandas as pd
from typing import Dict, List, Any
import time

from multi_agent_core import (
    CommunicationBus, SharedMemory, ConsensusProtocol, SupervisorAgent
)
from mas_assessment_agents import (
    LanguageControlAgent, CoherenceAgent, LexicalResourceAgent,
    TaskAchievementAgent, VerifierAgent
)


class MultiAgentAssessmentProcessor:
    """
    Coordinates multi-agent assessment with:
    - Agent communication
    - Consensus building  
    - Shared memory
    - Parallel execution
    """
    
    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model
        
        # Initialize core components
        self.comm_bus = CommunicationBus()
        self.shared_memory = SharedMemory()
        self.consensus_protocol = ConsensusProtocol(self.comm_bus, self.shared_memory)
        self.supervisor = SupervisorAgent(
            self.comm_bus, 
            self.shared_memory,
            self.consensus_protocol
        )
        
        # Initialize agents
        self._initialize_agents()
    
    def _initialize_agents(self):
        """Initialize and register all agents"""
        
        # Create assessment agents
        self.lc_agent = LanguageControlAgent(self.api_key, self.model)
        self.coh_agent = CoherenceAgent(self.api_key, self.model)
        self.lex_agent = LexicalResourceAgent(self.api_key, self.model)
        self.ta_agent = TaskAchievementAgent(self.api_key, self.model)
        self.verifier = VerifierAgent(self.api_key, self.model)
        
        # Register with communication bus
        self.comm_bus.register_agent(self.lc_agent)
        self.comm_bus.register_agent(self.coh_agent)
        self.comm_bus.register_agent(self.lex_agent)
        self.comm_bus.register_agent(self.ta_agent)
        self.comm_bus.register_agent(self.verifier)
        
        # Register with supervisor
        self.supervisor.register_agent(self.lc_agent)
        self.supervisor.register_agent(self.coh_agent)
        self.supervisor.register_agent(self.lex_agent)
        self.supervisor.register_agent(self.ta_agent)
    
    async def assess_single_response(self, student_id: str, prompt: str, 
                                    response: str, dli_items: List[str] = None,
                                    dli_mode: str = None) -> Dict[str, Any]:
        """
        Assess a single response using true multi-agent coordination
        """
        
        # Set DLI context if applicable
        if dli_items and dli_mode:
            self.lex_agent.set_dli_context(dli_items, dli_mode)
        
        try:
            # Supervisor coordinates the assessment
            result = await self.supervisor.coordinate_assessment(response, prompt)
            
            # Verify the assessments
            verification = await self.verifier.verify_assessments(
                result['initial_scores'],
                result['assessments']
            )
            
            result['verification'] = verification
            
            # Calculate weighted final score
            final_score = self._calculate_final_score(
                result['initial_scores'],
                result['consensus']
            )
            
            # Format result
            formatted_result = {
                'student_id': student_id,
                'overall_score': round(final_score, 1),
                'criterion_scores': result['initial_scores'],
                'consensus_info': result['consensus'],
                'verification': verification,
                'deliberation_occurred': result['deliberation_occurred'],
                'agent_observations': result['observations']
            }
            
            return formatted_result
            
        except Exception as e:
            print(f"[Error] Assessment failed for {student_id}: {str(e)}")
            raise
    
    def _calculate_final_score(self, criterion_scores: Dict[str, float],
                               consensus_info: Dict) -> float:
        """Calculate weighted final score"""
        
        # Use consensus score if deliberation occurred
        if consensus_info.get('consensus_reached'):
            base_score = consensus_info['final_score']
        else:
            # Weighted average if no consensus
            weights = {
                'LanguageControl': 0.20,
                'Coherence': 0.20,
                'LexicalResource': 0.20,
                'TaskAchievement': 0.40
            }
            
            base_score = sum(
                criterion_scores.get(agent, 50) * weight 
                for agent, weight in weights.items()
            )
        
        return base_score
    
    async def process_batch(self, df: pd.DataFrame, feedback_level: str,
                           dli_items: List[str] = None, dli_mode: str = None,
                           progress_callback=None) -> pd.DataFrame:
        """
        Process a batch of responses with multi-agent assessment
        
        Args:
            df: DataFrame with Student_ID, Question_Prompt, Student_Response
            feedback_level: 'A', 'B', 'C', or 'D'
            dli_items: List of DLI vocabulary (if applicable)
            dli_mode: 'Closed DLI' or 'Open DLI' (if applicable)
            progress_callback: Function to call with progress updates
        """
        
        results = []
        total = len(df)
        errors = 0
        
        for idx, row in df.iterrows():
            student_id = row['Student_ID']
            prompt = row['Question_Prompt']
            response = row['Student_Response']
            
            if progress_callback:
                progress_callback(idx + 1, total, student_id)
            
            # Retry logic
            max_retries = 3
            attempt = 0
            success = False
            
            while attempt < max_retries and not success:
                try:
                    # Assess with multi-agent system
                    assessment = await self.assess_single_response(
                        student_id, prompt, response, dli_items, dli_mode
                    )
                    
                    # Format based on feedback level
                    result = self._format_result(assessment, feedback_level)
                    results.append(result)
                    success = True
                    
                except Exception as e:
                    attempt += 1
                    if attempt == max_retries:
                        # Failed after all retries
                        results.append({
                            'Student_ID': student_id,
                            'Overall_Score': 'ERROR',
                            'Feedback': f'Processing failed: {str(e)}'
                        })
                        errors += 1
                        print(f"[Error] Failed to process {student_id} after {max_retries} attempts")
                    else:
                        await asyncio.sleep(2 ** attempt)  # Exponential backoff
        
        results_df = pd.DataFrame(results)
        
        return results_df, errors
    
    def _format_result(self, assessment: Dict, feedback_level: str) -> Dict:
        """Format assessment result based on feedback level"""
        
        result = {
            'Student_ID': assessment['student_id'],
            'Overall_Score': assessment['overall_score']
        }
        
        if feedback_level == 'A':
            # Score only
            pass
        
        elif feedback_level == 'B':
            # Brief feedback
            feedback_parts = []
            for agent, score in assessment['criterion_scores'].items():
                feedback_parts.append(f"{agent}: {score}/100")
            
            if assessment['deliberation_occurred']:
                feedback_parts.append("(Multi-agent deliberation occurred)")
            
            result['Feedback'] = " | ".join(feedback_parts)
        
        elif feedback_level == 'C':
            # Detailed feedback
            feedback = f"""Multi-Agent Assessment Results:

Criterion Scores:
{chr(10).join([f'- {agent}: {score}/100' for agent, score in assessment['criterion_scores'].items()])}

Consensus: {assessment['consensus_info']['method']}
Deliberation: {'Yes' if assessment['deliberation_occurred'] else 'No'}
Verification: {'Passed' if not assessment['verification']['anomalies_detected'] else 'Anomalies detected'}

Agent Observations:
{chr(10).join([f"- {obs['content']}" for obs in assessment['agent_observations'][:3]])}
"""
            result['Feedback'] = feedback
        
        elif feedback_level == 'D':
            # Full breakdown
            result['Language_Control'] = assessment['criterion_scores'].get('LanguageControl', 0)
            result['Coherence'] = assessment['criterion_scores'].get('Coherence', 0)
            result['Lexical_Resource'] = assessment['criterion_scores'].get('LexicalResource', 0)
            result['Task_Achievement'] = assessment['criterion_scores'].get('TaskAchievement', 0)
            
            result['Consensus_Method'] = assessment['consensus_info']['method']
            result['Deliberation'] = 'Yes' if assessment['deliberation_occurred'] else 'No'
            result['Verification_Status'] = 'Clean' if not assessment['verification']['anomalies_detected'] else 'Flagged'
            
            # Detailed feedback
            feedback = f"""Individual Agent Assessments:
"""
            for agent, score in assessment['criterion_scores'].items():
                feedback += f"\n{agent}: {score}/100"
            
            feedback += f"\n\nConsensus Process: {assessment['consensus_info']['method']}"
            feedback += f"\nDeliberation Rounds: {assessment['consensus_info'].get('rounds', 0)}"
            
            if assessment['verification']['anomalies']:
                feedback += f"\n\nVerification Notes:\n"
                feedback += "\n".join([f"- {a}" for a in assessment['verification']['anomalies']])
            
            result['Feedback'] = feedback
        
        return result


def run_multi_agent_assessment(df: pd.DataFrame, api_key: str, 
                               feedback_level: str, dli_items: List[str] = None,
                               dli_mode: str = None, progress_callback=None) -> tuple:
    """
    Synchronous wrapper for async multi-agent assessment
    
    Returns:
        (results_df, error_count)
    """
    
    processor = MultiAgentAssessmentProcessor(api_key)
    
    # Run async process
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        results_df, errors = loop.run_until_complete(
            processor.process_batch(df, feedback_level, dli_items, dli_mode, progress_callback)
        )
        return results_df, errors
    finally:
        loop.close()


# ============================================================================
# TESTING & VALIDATION
# ============================================================================

async def test_single_assessment():
    """Test the multi-agent system with a single response"""
    
    api_key = "your-api-key"  # Replace with actual key
    
    processor = MultiAgentAssessmentProcessor(api_key)
    
    test_response = """I like playing football because it is very fun and exciting. I play with my friends every weekend in the park. However, sometimes the weather is bad and we cannot play. Football helps me stay healthy and I make many friends."""
    
    test_prompt = "Describe your favorite hobby and explain why you enjoy it"
    
    print("[TEST] Starting multi-agent assessment...")
    result = await processor.assess_single_response(
        student_id="TEST_001",
        prompt=test_prompt,
        response=test_response
    )
    
    print("\n[RESULT]")
    print(f"Overall Score: {result['overall_score']}")
    print(f"Criterion Scores: {result['criterion_scores']}")
    print(f"Deliberation Occurred: {result['deliberation_occurred']}")
    print(f"Consensus Method: {result['consensus_info']['method']}")
    print(f"Verification: {'Clean' if not result['verification']['anomalies_detected'] else 'Anomalies detected'}")
    
    if result['verification']['anomalies']:
        print("\nAnomalies:")
        for anomaly in result['verification']['anomalies']:
            print(f"  - {anomaly}")
    
    print("\nAgent Observations:")
    for obs in result['agent_observations'][:3]:
        print(f"  - {obs['agent']}: {obs['content']}")


if __name__ == "__main__":
    # Run test
    asyncio.run(test_single_assessment())