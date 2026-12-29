# LLM Gateway en AWS

Pasarela única hacia modelos de IA: controla el gasto por equipo, reutiliza respuestas, elige modelo según la dificultad y cambia a un respaldo cuando uno falla.

## Por qué importa
Sin un punto de control, cada equipo llama a los modelos por su cuenta: no hay tope de gasto, se usan modelos caros para tareas simples y la caída de un modelo detiene las aplicaciones.

## Estado
| Parte | Estado |
|---|---|
| Pasarela y panel en local, modelos simulados | Listo, con pruebas |
| Proveedor de Amazon Bedrock | Escrito, sin probar contra AWS |
| Terraform (red, EKS, DynamoDB, S3 Vectors) | Pendiente |
| Panel publicado con inicio de sesión | Pendiente |

## Ejecutar en local
Ver [docs/manual-implementacion.md](docs/manual-implementacion.md).
