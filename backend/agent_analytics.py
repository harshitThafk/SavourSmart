"""
Agent Performance & Analytics System
====================================
Tracks and analyzes performance of each agent in the AIFood system.
"""

import json
from datetime import datetime
from typing import Dict, List, Any
from dataclasses import dataclass, asdict
from collections import defaultdict


@dataclass
class AgentMetric:
    """Tracks a single agent metric"""
    agent_name: str
    metric_name: str
    value: float
    timestamp: str
    user_id: int = None
    metadata: Dict[str, Any] = None
    
    def to_dict(self):
        return asdict(self)


class AgentPerformanceTracker:
    """
    Tracks and analyzes performance metrics for all agents.
    """
    
    def __init__(self):
        self.metrics: List[AgentMetric] = []
        self.agent_stats = defaultdict(lambda: {
            'requests': 0,
            'errors': 0,
            'avg_response_time': 0,
            'success_rate': 0,
            'total_response_time': 0
        })
    
    def log_metric(self, agent_name: str, metric_name: str, value: float, 
                   user_id: int = None, metadata: Dict = None):
        """Log a performance metric"""
        metric = AgentMetric(
            agent_name=agent_name,
            metric_name=metric_name,
            value=value,
            timestamp=datetime.now().isoformat(),
            user_id=user_id,
            metadata=metadata
        )
        self.metrics.append(metric)
    
    def log_agent_request(self, agent_name: str, response_time: float, 
                         success: bool = True, user_id: int = None):
        """Log agent request with response time"""
        stats = self.agent_stats[agent_name]
        stats['requests'] += 1
        stats['total_response_time'] += response_time
        stats['avg_response_time'] = stats['total_response_time'] / stats['requests']
        
        if not success:
            stats['errors'] += 1
        
        stats['success_rate'] = ((stats['requests'] - stats['errors']) / stats['requests']) * 100 if stats['requests'] > 0 else 0
        
        self.log_metric(
            agent_name, 
            'request_completed',
            response_time,
            user_id,
            {'success': success}
        )
    
    def get_agent_stats(self, agent_name: str) -> Dict[str, Any]:
        """Get statistics for a specific agent"""
        return self.agent_stats.get(agent_name, {})
    
    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all agents"""
        return dict(self.agent_stats)
    
    def get_metrics_for_agent(self, agent_name: str) -> List[Dict]:
        """Get all metrics logged for an agent"""
        return [m.to_dict() for m in self.metrics if m.agent_name == agent_name]
    
    def generate_report(self) -> str:
        """Generate a comprehensive performance report"""
        report = "╔════════════════════════════════════════════════╗\n"
        report += "║   Agent Performance Report                     ║\n"
        report += "╚════════════════════════════════════════════════╝\n\n"
        
        for agent_name, stats in self.agent_stats.items():
            report += f"📊 {agent_name.upper()}\n"
            report += f"  • Total Requests: {stats['requests']}\n"
            report += f"  • Errors: {stats['errors']}\n"
            report += f"  • Success Rate: {stats['success_rate']:.1f}%\n"
            report += f"  • Avg Response Time: {stats['avg_response_time']:.3f}s\n\n"
        
        return report


# Global tracker instance
agent_performance_tracker = AgentPerformanceTracker()


# Convenience functions for logging
def log_agent_request(agent_name: str, response_time: float, success: bool = True, user_id: int = None):
    """Log an agent request"""
    agent_performance_tracker.log_agent_request(agent_name, response_time, success, user_id)


def log_agent_metric(agent_name: str, metric_name: str, value: float, 
                    user_id: int = None, metadata: Dict = None):
    """Log a custom agent metric"""
    agent_performance_tracker.log_metric(agent_name, metric_name, value, user_id, metadata)


def get_performance_report() -> str:
    """Get performance report"""
    return agent_performance_tracker.generate_report()


def get_agent_stats(agent_name: str = None) -> Dict:
    """Get agent statistics"""
    if agent_name:
        return agent_performance_tracker.get_agent_stats(agent_name)
    return agent_performance_tracker.get_all_stats()
