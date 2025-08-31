import { Kafka, Consumer, Producer, EachMessagePayload } from 'kafkajs';

export class KafkaService {
  private kafka: Kafka;
  private producer: Producer | null = null;
  private consumers: Map<string, Consumer> = new Map();

  constructor(brokers: string[]) {
    this.kafka = new Kafka({
      clientId: 'ai-rt-gateway',
      brokers,
      retry: {
        initialRetryTime: 100,
        retries: 8,
      },
    });
  }

  async getProducer(): Promise<Producer> {
    if (!this.producer) {
      this.producer = this.kafka.producer();
      await this.producer.connect();
    }
    return this.producer;
  }

  async createConsumer(groupId: string): Promise<Consumer> {
    const consumer = this.kafka.consumer({ groupId });
    await consumer.connect();
    this.consumers.set(groupId, consumer);
    return consumer;
  }

  async subscribeToTopic(
    groupId: string,
    topic: string,
    handler: (payload: EachMessagePayload) => Promise<void>
  ): Promise<Consumer> {
    const consumer = await this.createConsumer(groupId);
    await consumer.subscribe({ topic, fromBeginning: false });
    
    await consumer.run({
      eachMessage: handler,
    });

    return consumer;
  }

  async publishMessage(topic: string, message: any, key?: string): Promise<void> {
    const producer = await this.getProducer();
    await producer.send({
      topic,
      messages: [{
        key,
        value: JSON.stringify(message),
        timestamp: Date.now().toString(),
      }],
    });
  }

  async disconnect(): Promise<void> {
    if (this.producer) {
      await this.producer.disconnect();
    }
    
    for (const consumer of this.consumers.values()) {
      await consumer.disconnect();
    }
    
    this.consumers.clear();
  }

  // Extract topic name from kafka:// URL
  static parseTopicFromUrl(url: string): string {
    const match = url.match(/kafka:\/\/[^\/]+\/(.+)$/);
    if (!match) {
      throw new Error(`Invalid Kafka URL format: ${url}`);
    }
    return match[1];
  }
}