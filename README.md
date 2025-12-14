

# **Implementação de Consistência Eventual e Causal em Aplicação de Twitter**

Este projeto implementa uma aplicação similar ao **Twitter** com **consistência eventual** e **consistência causal** usando o framework **FastAPI**. A aplicação simula um sistema distribuído onde diferentes réplicas (nós) compartilham posts e respostas, garantindo que as mensagens sejam processadas de forma consistente.

## **Objetivo**

O objetivo deste projeto é implementar dois modelos de consistência em sistemas distribuídos:

1. **Consistência Eventual**: Não há garantia de que as respostas (replies) são entregues na ordem exata dos posts. O sistema pode ter períodos de inconsistência, mas eventualmente todas as réplicas irão convergir para o mesmo estado.

2. **Consistência Causal**: Garantia de que as mensagens são entregues de forma consistente com a ordem de causalidade. As respostas só são entregues quando o post pai já foi recebido.

---

## **Tecnologias Utilizadas**

* **FastAPI**: Framework para construção de APIs.
* **Uvicorn**: Servidor ASGI para rodar o FastAPI.
* **Python 3.x**: Linguagem de programação.
* **Requests**: Biblioteca para requisições HTTP assíncronas entre réplicas.

---

## **Estrutura do Projeto**

O projeto é composto por dois arquivos principais:

* `consistencia-eventual.py`: Implementação da versão de consistência eventual.
* `consistencia-causal.py`: Implementação da versão de consistência causal, utilizando relógios vetoriais e buffer.

### **Descrição das Funções**

* **`/post`**: Cria um novo post e o envia para as outras réplicas. O post é acompanhado de um relógio vetorial para garantir consistência causal.
* **`/share`**: Recebe posts e respostas de outras réplicas e tenta processá-los de acordo com a consistência causal.

---

## **Como Rodar**

### **Passo 1: Instalação das Dependências**

Execute o comando abaixo para instalar as dependências necessárias:

```bash
pip install fastapi uvicorn requests
```

### **Passo 2: Inicialização das Réplicas**

1. Abra **3 terminais diferentes**.
2. Execute o script para iniciar cada réplica em uma porta diferente:

   **Terminal 1** (Réplica 0):

   ```bash
   python3 consistencia-causal.py 0
   ```

   **Terminal 2** (Réplica 1):

   ```bash
   python3 consistencia-causal.py 1
   ```

   **Terminal 3** (Réplica 2):

   ```bash
   python3 consistencia-causal.py 2
   ```

Cada réplica será executada em uma porta diferente:

* **Réplica 0**: `http://localhost:8080`
* **Réplica 1**: `http://localhost:8081`
* **Réplica 2**: `http://localhost:8082`

---

### **Passo 3: Testando o Sistema**

Você pode testar o sistema usando o **curl** ou qualquer ferramenta de requisições HTTP (Postman, Insomnia).

#### **1. Enviando uma Reply ANTES do Post**

Execute no **Terminal 2**:

```bash
curl -X POST http://localhost:8081/post \
-H "Content-Type: application/json" \
-d '{
  "processId": 1,
  "evtId": "r1",
  "parentEvtId": "p1",
  "author": "Bob",
  "text": "Reply antes do post",
  "vclock": []
}'
```

Isso vai armazenar a resposta **no buffer**, pois o post ainda não foi recebido.

#### **2. Enviando o Post**

Execute no **Terminal 1**:

```bash
curl -X POST http://localhost:8080/post \
-H "Content-Type: application/json" \
-d '{
  "processId": 0,
  "evtId": "p1",
  "author": "Alice",
  "text": "Post original",
  "vclock": []
}'
```

O post será enviado e, como o buffer já tem a reply, ela será **entregue imediatamente** após o post ser recebido, sem causar inconsistência.

---

## **Funcionamento da Consistência Eventual**

Na consistência eventual, **replies órfãs** podem ocorrer. Isso significa que a resposta a um post pode ser enviada e armazenada **antes** do post ser de fato recebido pela réplica, o que pode gerar **inconsistência temporária**. Eventualmente, todas as réplicas convergem para o mesmo estado quando todas as mensagens forem entregues.

---

## **Funcionamento da Consistência Causal**

A versão de consistência causal garante que **não haverá replies órfãs**. Isso é feito por meio de **relógios vetoriais** e de um **buffer**, que armazena as respostas até que todos os posts pai sejam recebidos. Assim, as respostas só são entregues quando todas as dependências causais forem satisfeitas.

* **Relógio Vetorial**: Cada réplica mantém um vetor de timestamps, garantindo que eventos que dependem de outros sejam entregues na ordem correta.
* **Buffer**: Mensagens que não podem ser entregues (por exemplo, replies sem post pai) ficam armazenadas no buffer até que a dependência seja resolvida.

---

## **Fluxo do Sistema**

1. **Post é criado**: Um post é criado localmente, com seu relógio vetorial atualizado.
2. **Mensagem é enviada para outras réplicas**: O post é enviado para as outras réplicas através de requisições HTTP.
3. **Recebimento de mensagens**: Quando uma réplica recebe um post ou reply de outra réplica, ela verifica se pode entregar a mensagem imediatamente ou se precisa armazená-la no buffer (caso não tenha recebido o post pai).
4. **Drenagem do buffer**: Assim que uma réplica recebe o post pai de uma reply, ela drena o buffer e entrega as respostas armazenadas.

---

## **Considerações Finais**

Este projeto demonstra de forma prática como implementar dois modelos de consistência em sistemas distribuídos, utilizando conceitos de **relógios vetoriais** e **buffer** para garantir consistência causal. A implementação pode ser expandida para cenários mais complexos de sistemas distribuídos em larga escala.
