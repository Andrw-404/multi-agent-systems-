import random

from spade.agent import Agent
from spade.behaviour import OneShotBehaviour
from spade.message import Message

class LVPBehaviour(OneShotBehaviour):
    async def run(self):
        agent = self.agent
        t = len(agent.history) - 1

        for neighbor_jid in agent.neighbors:
            delay = random.randint(0, min(t, agent.max_delay))
            noise = random.uniform(-agent.noise, agent.noise)
            msg = Message(to=neighbor_jid)
            msg.body = str(agent.history[t - delay] + noise)
            await self.send(msg)

        difference_sum = 0.0
        for _ in agent.neighbors:
            msg = await self.receive(timeout=5)
            if msg is None:
                raise TimeoutError(f"{agent.agent_name} не получил сообщение от соседа")
            difference_sum += float(msg.body) - agent.value

        agent.value += agent.alpha * difference_sum
        agent.history.append(agent.value)


class NodeAgent(Agent):
    def __init__(self, data, alpha, noise, max_delay):
        super().__init__(data["jid"], data["password"])
        self.agent_name = data["name"]
        self.value = data["value"]
        self.history = [self.value]
        self.neighbors = []
        self.alpha = alpha
        self.noise = noise
        self.max_delay = max_delay

    def print_result(self):
        print(f"Среднее, вычисленное агентом {self.agent_name.removeprefix('agent')}: {self.value:.4f}")