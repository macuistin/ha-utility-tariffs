# Voice and AI assistants

Home Assistant's Assist, and the AI assistants that connect to it, can answer questions about your
bill, your savings and your tariff. This page says what they can ask, what you need to turn on and
where your data goes.

## What you can ask

Seven read-only tools are offered to an AI conversation agent. Ask in your own words and the agent
picks the tool.

| You ask | Tool | It answers with |
| --- | --- | --- |
| "What is my bill so far?" "What will it be?" | `utility_tariffs__get_bill` | The bill so far, the energy used, where it is heading, the last bill and the days covered |
| "What did it cost today?" "And yesterday?" | `utility_tariffs__get_cost` | One day's cost and energy |
| "How much have my solar panels and battery saved?" | `utility_tariffs__get_savings` | The saving this bill period, and the bill with and without |
| "How can I save money?" | `utility_tariffs__get_ways_to_save` | Each way the last four weeks show, with its worth a month |
| "Is my tariff the best one?" | `utility_tariffs__get_cheapest_plan` | Where your plan ranks, the cheapest plan and what it would have saved |
| "When is electricity cheapest?" | `utility_tariffs__get_cheapest_time` | The cheapest window for a job of a length you give, as local clock times |
| "What is the price now?" "When does it change?" | `utility_tariffs__get_price_now` | The price and band now, the next change and the price after it |

A tool says plainly when it has nothing to answer with, for example when no energy meter is set. It
never guesses. Each tool takes an optional `fuel` (electricity or gas). The time tool also takes
`minutes`, and the cost tool takes `day` (today or yesterday).

## What you need

- A Home Assistant release that offers tools to the Assist API. The tools do not appear on an older release.
- A conversation agent that uses AI, such as an OpenAI, Google or Anthropic agent, or a local one such as Ollama.
- **Assist** chosen in the agent's AI tools option.
- At least one tariff followed. Bill and savings need the energy meters set in the options.

The built-in Home Assistant agent without AI does not call tools. For it, expose the sensors you
want to ask about (Bill so far, Last bill, Savings this bill period, Plan rank) and ask for them by
name.

## Why tools and not only sensors

An assistant sees an exposed sensor's name, state and unit, and a short list of attributes. The
name of the cheapest plan, the cheap window and the detail of the bill live in attributes, so a
sensor alone cannot answer those. The tools return them as figures, and the agent words the answer in
the language you speak.

## Privacy

Everything runs inside Home Assistant. The tools read what the integration already holds and call no
outside service. Nothing leaves your home unless you choose a cloud assistant. In that case the
question and the tool's answer, which are figures from your bill, go to the provider you chose. A
local agent keeps all of it at home. An AI app that connects through Home Assistant's MCP server gets
the same tools, and that needs your instance to be reachable from the internet.

## Other assistants

Alexa and Google Assistant, through Home Assistant Link, read exposed sensors only. They do not call
these tools.
