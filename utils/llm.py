import os
from typing import Any

try:
    # Updated import for 2025+ LangChain versions
    from langchain_aws.chat_models import ChatBedrock
except Exception as e:
    raise ImportError(
        "Amazon Bedrock integration is missing. "
        "Install it with: pip install langchain-aws boto3"
    ) from e

from langchain_google_genai import ChatGoogleGenerativeAI

try:
    from langchain_openai import AzureChatOpenAI
except Exception:
    AzureChatOpenAI = None

def get_google_llm(
    model_name: str | None = None, temperature: float = 0.2
) -> Any:
    """
    Return a Google Gemini LLM using ChatGoogleGenerativeAI.

    Requirements:
      - GOOGLE_API_KEY in environment variables.
    """

    if ChatGoogleGenerativeAI is None:
        raise ImportError(
            "Google Gemini integration missing. Install: pip install langchain-google-genai"
        )

    api_key = os.getenv("GOOGLE_GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_GEMINI_API_KEY not set in environment variables.")

    model_name = model_name or os.getenv("GOOGLE_GEMINI_MODEL", "gemini-2.5-flash-lite")

    # print(f"[llm] Using Google Gemini → {model_name}")

    try:
        return ChatGoogleGenerativeAI(
            model=model_name,
            temperature=temperature,
            google_api_key=api_key,
        )
    except Exception as e:
        raise RuntimeError(f"Could not initialize Google Gemini: {e}") from e


def get_aws_llm(temperature: float = 0.2) -> Any:
    """
    Return an AWS Bedrock chat model (ChatBedrock) instance.

    Requirements (via env or .env):
      - AWS_ACCESS_KEY_ID
      - AWS_SECRET_ACCESS_KEY
      - AWS_REGION (default: us-east-1)
      - (Optional) AWS_BEDROCK_MODEL_ID

    Default model: Anthropic Claude 3 Sonnet.
    """

    # model_id = os.getenv("AWS_BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0")
    # region_name = os.getenv("AWS_REGION", "us-east-1")
    # access_key = os.getenv("AWS_ACCESS_KEY_ID")
    # secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")

    model_id = os.getenv("AWS_BEDROCK_MODEL_ID") or "anthropic.claude-3-sonnet-20240229-v1:0"
    # print("model id:",model_id)
    region_name = os.getenv("AWS_REGION") or "us-east-1"
    # print("region name:",region_name)
    access_key = os.getenv("AWS_ACCESS_KEY_ID") or "AKIFU7EXAMPLE"
    # print("access key:",access_key)
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY") or "eebdJMLV04wGYAEXAMPLE"
    # print("secret key:",secret_key)

    if not access_key or not secret_key:
        raise RuntimeError("AWS credentials are not set. Provide AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in environment variables or .env")

    # print(f"[llm] Using Amazon Bedrock LLM model_id={model_id}, region={region_name}")

    try:
        # Set environment variables for boto3
        os.environ["AWS_ACCESS_KEY_ID"] = access_key
        os.environ["AWS_SECRET_ACCESS_KEY"] = secret_key
        os.environ["AWS_DEFAULT_REGION"] = region_name
        
        # Instantiate Bedrock model client
        return ChatBedrock(
            model_id=model_id,
            region_name=region_name,
            model_kwargs={"temperature": temperature},
        )
    except Exception as e:
        print(f"[llm] Failed to initialize Bedrock model: {e}")
        raise RuntimeError("Could not initialize Amazon Bedrock client.") from e

   

def get_azure_llm(temperature: float = 0.2) -> Any:
    """Explicitly construct and return an AzureChatOpenAI instance.

    Use this if you want to bypass the automatic AWS-vs-Azure selection and always
    use the Azure-backed model. Raises RuntimeError if AzureChatOpenAI isn't
    installed or configured.
    """
    if AzureChatOpenAI is None:
        raise RuntimeError(
            "AzureChatOpenAI is not available (install langchain_openai or ensure it's importable)."
        )

    return AzureChatOpenAI(
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        api_version=os.getenv("AZURE_OPENAI_DEPLOYMENT_VERSION"),
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        deployment_name=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME"),
        temperature=temperature,
    )
