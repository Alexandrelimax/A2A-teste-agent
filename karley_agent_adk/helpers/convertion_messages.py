import logging
from a2a.types import (
    FilePart as A2AFilePart,
    FileWithBytes as A2AFileWithBytes,
    FileWithUri as A2AFileWithUri,
    Part as A2APart,
    TextPart as A2ATextPart,
)
from google.genai.types import (
    Part as GenAIPart, 
    FileData as GenAIFileData, 
    Blob as GenAIBlob
)

logger = logging.getLogger(__name__)

def convert_a2a_parts_to_genai(parts: list[A2APart]) -> list[GenAIPart]:
    """Converte uma lista de Parts do A2A para o formato do Google Gen AI."""
    return [convert_a2a_part_to_genai(part) for part in parts]

def convert_a2a_part_to_genai(part: A2APart) -> GenAIPart:
    """Converte um objeto Part individual do A2A para Google Gen AI."""
    root = part.root
    
    # Caso seja Texto
    if isinstance(root, A2ATextPart):
        return GenAIPart(text=root.text)
    
    # Caso seja Arquivo
    if isinstance(root, A2AFilePart):
        if isinstance(root.file, A2AFileWithUri):
            return GenAIPart(
                file_data=GenAIFileData(
                    file_uri=root.file.uri, 
                    mime_type=root.file.mimeType
                )
            )
        if isinstance(root.file, A2AFileWithBytes):
            # Garante que os dados estejam em bytes para o Blob
            data_bytes = root.file.bytes
            if isinstance(data_bytes, str):
                data_bytes = data_bytes.encode("utf-8")
                
            return GenAIPart(
                inline_data=GenAIBlob(
                    data=data_bytes,
                    mime_type=root.file.mimeType or "application/octet-stream",
                )
            )
        raise ValueError(f"Tipo de arquivo A2A não suportado: {type(root.file)}")
    
    raise ValueError(f"Tipo de Part A2A não suportado: {type(part)}")

def convert_genai_parts_to_a2a(parts: list[GenAIPart]) -> list[A2APart]:
    """Converte uma lista de Parts do Google Gen AI de volta para o protocolo A2A."""
    return [
        convert_genai_part_to_a2a(part)
        for part in parts
        if (part.text or part.file_data or part.inline_data)
    ]

def convert_genai_part_to_a2a(part: GenAIPart) -> A2APart:
    """Converte um objeto Part individual do Google Gen AI para A2A."""
    # Resposta em Texto
    if part.text:
        return A2APart(root=A2ATextPart(text=part.text))
    
    # Resposta com URI de Arquivo
    if part.file_data:
        if not part.file_data.file_uri:
            raise ValueError("URI do arquivo está faltando no GenAI Part")
        return A2APart(
            root=A2AFilePart(
                file=A2AFileWithUri(
                    uri=part.file_data.file_uri,
                    mimeType=part.file_data.mime_type,
                )
            )
        )
    
    # Resposta com Bytes (Inline)
    if part.inline_data:
        if not part.inline_data.data:
            raise ValueError("Dados inline (blob) faltando no GenAI Part")
        
        # O A2A FileWithBytes espera uma string (usualmente base64 ou decodificada)
        # dependendo da sua implementação, mas aqui mantemos a lógica de decode
        return A2APart(
            root=A2AFilePart(
                file=A2AFileWithBytes(
                    bytes=part.inline_data.data.decode("utf-8") if isinstance(part.inline_data.data, bytes) else part.inline_data.data,
                    mimeType=part.inline_data.mime_type,
                )
            )
        )
        
    raise ValueError(f"Tipo de Part GenAI não suportado para conversão: {part}")