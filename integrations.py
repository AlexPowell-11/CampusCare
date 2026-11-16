class NotificationGateway:
    def send(self,channel,destination,message): return {'status':'SENT','provider_id':f'{channel}-demo'}
